#!/usr/bin/env python3
"""Read-only usbmuxd and lockdownd check for the marble USB test device. Never pairs."""
import argparse
import json
import plistlib
import socket
import struct
import sys

TEST_SERIAL = '00008030001d54540a05002e1b2c3d4e5f607182'
LIMIT = 1024 * 1024


def exact(sock, count):
    if not 0 < count <= LIMIT:
        raise ValueError('invalid reply size')
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise EOFError('short reply')
        data.extend(chunk)
    return bytes(data)


def reply(sock, length):
    result = plistlib.loads(exact(sock, length))
    if not isinstance(result, dict):
        raise ValueError('expected plist dictionary')
    return result


def mux(sock, op, **fields):
    body = plistlib.dumps(dict(MessageType=op, ClientVersionString='1.0', ProgName='marble-probe',
                               kLibUSBMuxVersion=3, **fields))
    sock.sendall(struct.pack('<4I', len(body) + 16, 1, 8, 1) + body)
    length, version, kind, tag = struct.unpack('<4I', exact(sock, 16))
    if (version, kind, tag) != (1, 8, 1):
        raise ValueError('unexpected usbmuxd header')
    return reply(sock, length - 16)


def select_device(devices):
    matches = []
    for entry in devices:
        props = entry.get('Properties', {})
        if (props.get('ConnectionType') == 'USB' and props.get('ProductID') == 0x12a8 and
                props.get('SerialNumber', '').replace('-', '').lower() == TEST_SERIAL):
            device_id = entry.get('DeviceID', props.get('DeviceID'))
            if type(device_id) is not int or device_id <= 0 or props.get('DeviceID', device_id) != device_id:
                raise ValueError('invalid USB DeviceID')
            matches.append(device_id)
    if len(matches) != 1:
        raise ValueError(f'expected one marble USB device, matched {len(matches)}')
    return matches[0]


def lockdown(sock, request, **fields):
    body = plistlib.dumps(dict(Label='marble-probe', Request=request, **fields))
    sock.sendall(struct.pack('>I', len(body)) + body)
    result = reply(sock, struct.unpack('>I', exact(sock, 4))[0])
    if result.get('Request') != request or 'Error' in result:
        raise ValueError(f'lockdownd refused or mismatched {request}')
    return result


def open_mux():
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(6)
        sock.connect('/var/run/usbmuxd')
        return sock
    except Exception:
        sock.close()
        raise


def probe(list_only, report, connect=open_mux):
    report['stage'] = 'ListDevices'
    with connect() as sock:
        devices = mux(sock, 'ListDevices').get('DeviceList')
        if not isinstance(devices, list):
            raise ValueError('no USB device list')
        device_id = select_device(devices)
    report['matched_usb'] = True
    if list_only:
        return
    with connect() as sock:
        report['stage'] = 'Connect'
        response = mux(sock, 'Connect', DeviceID=device_id, PortNumber=socket.htons(62078))
        if response.get('MessageType') != 'Result' or response.get('Number') != 0:
            raise ValueError(f"usbmuxd Connect result {response.get('Number')}")
        report['stage'] = 'QueryType'
        if lockdown(sock, 'QueryType').get('Type') != 'com.apple.mobile.lockdown':
            raise ValueError('unexpected service')
        report['lockdownd'] = True
        for key, expected in [('ProductType', 'iPhone10,3'), ('ProductVersion', '16.7.16'), ('BuildVersion', '20H392')]:
            report['stage'] = key
            value = lockdown(sock, 'GetValue', Key=key).get('Value')
            if value != expected:
                raise ValueError(f'unexpected {key}')
            report[key] = value
        report['stage'] = 'identity-verified'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list-only', action='store_true', help='only check USB transport membership')
    args = parser.parse_args()
    report = {'matched_usb': False, 'lockdownd': False}
    try:
        probe(args.list_only, report)
    except (OSError, ValueError, EOFError, plistlib.InvalidFileException, TypeError, AttributeError) as e:
        report['error'] = str(e) if isinstance(e, (OSError, EOFError)) or type(e) is ValueError else type(e).__name__
    print(json.dumps(report))
    return int('error' in report)


if __name__ == '__main__':
    sys.exit(main())

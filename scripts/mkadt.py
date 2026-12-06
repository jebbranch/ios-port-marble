#!/usr/bin/env python3
"""Build the minimal Apple Device Tree that the MARBLE xnu needs to boot.

Only what the early boot path actually reads; every MMIO address comes from
the marble live FDT (Redmi Note 12 Turbo, SM7475), logs/fdt/marble-live.dts.
Usage:  mkadt.py OUT.adt [--dump] [--qemu] [--highmem] [--native]
"""
import hashlib, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adt  # noqa: E402

# Kernel-managed low RAM (unused on marble: the low bank is full of Qualcomm
# carve-outs). Use --highmem.
PHYS_BASE = 0xb0000000
MEM_SIZE = 0x4d000000
# --highmem (phone): marble's live FDT has <0x840000000 0x140000000> (5 GiB,
# 33-38 GiB, contiguous). The first 4 GiB fit entirely inside that bank, so
# the kernel never touches the hole before the 38 GiB bank.
HIGH_PHYS_BASE = 0x840000000
HIGH_MEM_SIZE = 0x100000000
# --midmem (phone): the 8 GiB bank <0x980000000 0x200000000>, if 4 GiB is too
# tight for userland later.
MID_PHYS_BASE = int(__import__("os").environ.get("MIDBASE", "0x980000000"), 16)
MID_MEM_SIZE = int(__import__("os").environ.get("MIDSIZE", "0x200000000"), 16)
# /arm-io children are relative to this; it must not be 0 (serial_init bails)
SOC_BASE = 0x01000000

# GICv3: GICD 0x17100000 / GICR 0x17180000, 8 redistributors, stride 0x40000.
# (XNU's GICR_PE_SIZE is still 0x20000 in the marble patch; X1 boots with
# cpus=1, which only uses redistributor 0 at offset 0. Patch before 8 CPUs.)
GICD, GICD_SIZE = 0x17100000, 0x10000
GICR, GICR_SIZE = 0x17180000, 0x200000
# cont_splash_region left lit by ABL
FB, FB_SIZE = 0xb8000000, 0x2b00000
MARBLE_ECID = 0x4d4152424c450001  # 'MARBLE' + 1, synthetic
FB_W, FB_H, FB_STRIDE = 1080, 2400, 1080 * 4
# Internal UFS host (ufshc@1d84000 "ufs_mem"); QEMU virt has none
UFS, UFS_SIZE = 0x1d84000, 0x3000
TIMEBASE = 19200000
VTIMER_INTID = 27  # architected virtual timer PPI 11 -> INTID 27
# QEMU virt (-M virt,gic-version=3 -cpu cortex-a76): GICD/GICR and the generic timer's CNTFRQ
QEMU_GICD, QEMU_GICR, QEMU_TIMEBASE = 0x08000000, 0x080a0000, 62500000
QEMU_VTIMER_INTID = 27

BOOT_MANIFEST_HASH = hashlib.sha384(b'marble boot manifest').digest()
WIFI_MAC = bytes([0x00, 0x03, 0x7f, 0x12, 0x24, 0xfd])

# The iOS userland is the iPhone X (iPhone10,3 / D22AP) IPSW. MobileGestalt
# derives product type, device class, home-button-less UI, artwork etc. from
# the root identity and /product of the real D22AP device tree. That tree is
# an Apple artifact (kept out of git): extract it from the IPSW with
#   tools/remotezip.py URL DeviceTree.d22ap.im4p DIR
#   ipsw img4 im4p extract DIR/Firmware/all_flash/DeviceTree.d22ap.im4p -o d22ap.adt
D22AP_ADT = os.environ.get('D22AP_ADT', os.path.join(os.path.dirname(os.path.abspath(__file__)), '../research/ipsw-x/d22ap.adt'))


def d22ap_product(path=D22AP_ADT):
    """/product properties of the real D22AP tree, without the syscfg
    placeholders iBoot would fill in (flag bit set) and the node bookkeeping."""
    if not os.path.exists(path):
        print(f'warning: {path} missing, no /product node', file=sys.stderr)
        return None
    root, _ = adt.parse(open(path, 'rb').read())
    for c in root.children:
        if dict((k, v) for k, f, v in c.props).get('name') == b'product\0':
            return [(k, v) for k, f, v in c.props if not f and k not in ('name', 'AAPL,phandle')]
    raise SystemExit(f'{path}: no /product node')


def d22ap_product_child(name, path=D22AP_ADT):
    """/product/<name> properties from the real D22AP tree.

    MobileGestalt answers the (obfuscated) haptics capability keys from
    IODeviceTree:/product/haptics: 'closed-loop' and
    'supports-3rd-party-haptics' are the values it reads.  d22ap_product()
    only copies /product's own properties, so without this node every
    haptics capability reads false and iOS hides the Vibration UI and
    refuses to play haptics at all."""
    if not os.path.exists(path):
        return None
    root, _ = adt.parse(open(path, 'rb').read())
    for c in root.children:
        if dict((k, v) for k, f, v in c.props).get('name') == b'product\0':
            for pc in c.children:
                if pc.name == name:
                    return [(k, v) for k, f, v in pc.props
                            if not f and k not in ('name', 'AAPL,phandle')]
    return None


def d22ap_arm_io_child(name, path=D22AP_ADT):
    """/arm-io/<name> properties from the real D22AP tree.

    Haptics.framework resolves the Callan provider through the
    haptics-support-interface device-tree node.  Copy only properties that
    iBoot does not fill in: the real tcal-cal/pscl-cal entries are marked as
    placeholders and contain syscfg references rather than calibration data."""
    if not os.path.exists(path):
        return None
    root, _ = adt.parse(open(path, 'rb').read())
    for c in root.children:
        if c.name == 'arm-io':
            for ac in c.children:
                if ac.name == name:
                    return [(k, v) for k, f, v in ac.props
                            if not f and k not in ('name', 'AAPL,phandle')]
    return None


u32 = lambda *v: struct.pack('<%dI' % len(v), *v)
u64 = lambda *v: struct.pack('<%dQ' % len(v), *v)
cstr = lambda s: s.encode() + b'\0'


def node(name, props=(), children=()):
    n = adt.Node()
    n.props = [('name', 0, cstr(name))] + [(k, 0, v) for k, v in props]
    n.children = list(children)
    return n


def build(seed=None, qemu=False, highmem=False, native=False, midmem=False):
    """qemu=True: same tree, but with QEMU virt's GIC addresses and CNTFRQ (tools/qemu-marble.py)."""
    phys_base, mem_size = ((MID_PHYS_BASE, MID_MEM_SIZE) if midmem else
                           (HIGH_PHYS_BASE, HIGH_MEM_SIZE) if highmem else (PHYS_BASE, MEM_SIZE))
    gicd, gicr, timebase = (QEMU_GICD, QEMU_GICR, QEMU_TIMEBASE) if qemu else (GICD, GICR, TIMEBASE)
    seed = seed if seed is not None else os.urandom(64)
    phandle = iter(range(1, 1000))
    ph = lambda: ('AAPL,phandle', u32(next(phandle)))

    chosen = node('chosen', [
        ph(),
        ('dram-base', u64(phys_base)),
        ('dram-size', u64(mem_size)),
        ('random-seed', seed),
        ('debug-enabled', u32(1)),
        ('firmware-version', cstr('marble-shim')),
        ('system-firmware-version', cstr('marble-shim')),
        # iBoot's SHA-384 of the boot manifest; /sbin/mount -P 1 exits unless
        # it exists (bind mounts /private/preboot/<hex>/usr/standalone/firmware,
        # tolerating a missing directory). Fixed stand-in value.
        ('boot-manifest-hash', BOOT_MANIFEST_HASH),
        # libimg4 (cryptexd) aborts "failed to get crypto algorithm" without
        # it; real A11+ device trees say sha2-384.
        ('crypto-hash-method', cstr('sha2-384')),
        # MobileGestalt's screen class: display-scale (u32, default 0) comes
        # from /chosen, the pixel size from IOMobileFramebuffer. Scale 0 makes
        # SpringBoard's FBSDisplayMode "infxinf@0x" invalid. 1080x2400 @3x =
        # 360x800 points (like iPhone X class devices).
        ('display-scale', u32(3)),
        # XNU derives IOPlatformUUID (gethostuuid) from these on arm; without
        # them CFPreferences cannot use kCFPreferencesCurrentHost (no ByHost
        # files), so e.g. DataMigration never records LastSystemVersion and
        # migrates on every boot. Synthetic ECID (not the phone's); chip-id
        # of the A11 that the iPhone X userland expects.
        ('unique-chip-id', struct.pack('<Q', MARBLE_ECID)),
        ('chip-id', u32(0x8015)),
        # Security status as on a dev-fused, undemoted board (tuple 0,0,1,1):
        # MobileGestalt reads these from /chosen, and mobileactivationd's
        # DeviceType then takes its native "Hactivation" branch (state
        # Activated without an activation record; no SEP, no baseband here).
        ('certificate-production-status', u32(0)),
        ('effective-production-status-ap', u32(0)),
        ('certificate-security-mode', u32(1)),
        ('effective-security-mode-sep', u32(1)),
        # MobileGestalt WifiAddressData + IODeviceTree:/chosen fallback for en0
        ('mac-address-wifi0', WIFI_MAC),
    ], [node('memory-map', [ph()]),
        # Local boot policy (kern_csr.c): SIP relaxed like `csrutil disable`
        # (lp-sip0: untrusted kexts, unrestricted FS, task_for_pid, kernel
        # debugger, dtrace, nvram), lp-sip1: unauthenticated (unsealed) root.
        # The iOS shared cache is in no trust cache, so dyld can only map it
        # with CSR_ALLOW_UNRESTRICTED_FS (vm_unix.c shared region checks).
        node('asmb', [ph(), ('lp-sip0', u64(0x6f)), ('lp-sip1', u32(1))])])

    # MARBLE SMP: all eight cores. MPIDRs come straight from the stock DTB
    # (cpu@0..cpu@700): four A510 at 0x000-0x300, three A710 at 0x400-0x600,
    # one X2 at 0x700.  MARBLE builds with MAX_CPU_CLUSTERS=1, so every core
    # stays CLUSTER_TYPE_SMP (cluster-id 0); set cluster to 'E'/'P' only
    # together with a MAX_CPU_CLUSTERS=2 patch.  clock-frequency is the real
    # per-core max, which the scheduler uses as a capacity hint even in SMP.
    # Keep qcom,kryo470: the MarbleCPU IONameMatch (0018) uses it.
    # QEMU retains its original single-CPU tree.
    if qemu:
        cpu_table = [(0, 1804800000)]  # (MPIDR, max kHz * 1000)
    else:
        cpu_table = [
            (0x000, 1804800000), (0x100, 1804800000),
            (0x200, 1804800000), (0x300, 1804800000),
            (0x400, 2496000000), (0x500, 2496000000),
            (0x600, 2496000000), (0x700, 2918400000),
        ]
    cpu_nodes = []
    for core, (mpidr, clk) in enumerate(cpu_table):
        cpu_nodes.append(node(f'cpu{core}', [
            ph(),
            ('device_type', cstr('cpu')),
            ('compatible', cstr('qcom,kryo260') + cstr('qcom,kryo470') + cstr('ARM,v8')),
            ('reg', u32(mpidr)),  # actual MPIDR Aff1:Aff0, NOT logical ID
            ('cpu-id', u32(core)),   # descriptive: XNU assigns IDs by DT order
            ('cluster-id', u32(0)),  # descriptive; see ml_parse_cpu_topology
            ('cluster-type', u32(0)),  # CLUSTER_TYPE_SMP (MAX_CPU_CLUSTERS=1)
            ('die-cluster-id', u32(0)),
            ('cluster-core-id', u32(core)),
            ('l2-cache-id', u32(0)),
            ('l3-cache-id', u32(0)),
            ('state', cstr('running' if core == 0 else 'stopped')),
            ('timebase-frequency', u32(timebase)),
            ('clock-frequency', u32(clk)),
            ('bus-frequency', u32(100000000)),
            ('memory-frequency', u32(3200000000)),  # LPDDR5, descriptive
            ('peripheral-frequency', u32(timebase)),
            ('fixed-frequency', u32(timebase)),
        ]))
    cpus = node('cpus', [ph(), ('#address-cells', u32(1)),
                         ('#size-cells', u32(0))], cpu_nodes)

    gic = node('gic', [
        ph(),
        ('compatible', cstr('arm,gic-v3')),
        ('interrupt-controller', b''),
        ('virtual-timer-intid', u32(QEMU_VTIMER_INTID if qemu else VTIMER_INTID)),
        ('reg', u64(gicd - SOC_BASE, GICD_SIZE, gicr - SOC_BASE, GICR_SIZE)),
    ])
    arm_io_children = [gic,
        # No hardware: watchdogd checks IODeviceTree:/arm-io/wdt for no-pmu and
        # otherwise crashes trying to set the PMU boot stage (customer builds
        # ignore the -wdt_no_pmu boot-arg).
        node('wdt', [ph(), ('no-pmu', u32(1))]),
        # Main display: IOMobileFramebuffer.framework counts /arm-io children
        # with this device_type and reads the canvas size from the node
        # (the presented iPhone X size, see MarbleFramebuffer.cpp);
        # the kernel's AppleCLCD matches the compatible string.
        # launchd starts wifid only when the device tree has a "wlan" node
        # (com.apple.wifid _LimitLoadToDeviceTree = wlan, marconi-wifi)
        node('wlan', [
            ph(),
            ('device_type', cstr('wlan')),
            ('compatible', cstr('marble,wcn6856')),
            ('status', cstr('okay')),
            ('local-mac-address', WIFI_MAC),
        ]),
        node('disp0', [
            ph(),
            ('device_type', cstr('display-subsystem')),
            ('compatible', cstr('marble,display')),
            # --native: present the real 1080x2400 panel (needed for direct MDP scanout,
            # which must match the canvas: marblefb_native=1 with a 1125x2436 canvas makes
            # backboardd ask for a hardware scaler that does not exist)
            ('canvas-width', u32(1080 if native else 1125)),
            ('canvas-height', u32(2400 if native else 2436)),
        ])]
    # Apple's Callan haptics driver matches the device-tree provider by this
    # interface node.  The Redmi's HAP is bridged by MarbleHaptics, but without
    # the node Haptics.framework never reaches the user client.
    haptics_support_props = d22ap_arm_io_child('haptics-support-interface')
    if haptics_support_props is not None:
        arm_io_children.append(node('haptics-support-interface',
                                    [ph()] + haptics_support_props))
    arm_io = node('arm-io', [
        ph(),
        ('device_type', cstr('marble-io')),
        ('compatible', cstr('marble-io') + cstr('arm-io')),
        ('#address-cells', u32(2)),
        ('#size-cells', u32(2)),
        ('ranges', u64(0, SOC_BASE, 0x100000000 - SOC_BASE)),
    ], arm_io_children)

    fbcon = node('marble-fbcon', [
        ph(),
        ('reg', u64(FB, FB_SIZE)),
        ('width', u32(FB_W)),
        ('height', u32(FB_H)),
        ('stride', u32(FB_STRIDE)),
    ])

    # bsd/dev/marble_ufs.c: the UFS host ABL leaves running (absolute physical reg).
    ufs = node('marble-ufs', [
        ph(),
        ('compatible', cstr('qcom,ufshc')),
        ('reg', u64(UFS, UFS_SIZE)),
    ])

    # pmap_compute_max_asids requires the node even when no overrides are set.
    # An absent pmap-max-asids property selects XNU's own MAX_ASIDS default.
    # No effaceable storage: keybagd then reads /private/var/keybags/systembag.kb
    # as a plain plist instead of decrypting it with the effaceable key.
    defaults = node('defaults', [ph(), ('no-effaceable-storage', u32(1))])

    # MobileGestalt HomeButtonType = IODeviceTree:/buttons home-button-type
    # (D22AP: 2, no Home button; absent = 0 = Home-button device).
    buttons = node('buttons', [
        ph(),
        ('button-names', cstr('volup') + cstr('voldown') + cstr('hold')),
        ('home-button-type', u32(2)),
        ('opposed-power-vol-buttons', u32(1)),
    ])

    product_props = d22ap_product()
    # Our framebuffer is sRGB 8-bit. With the iPhone X's 'P3' MobileGestalt says
    # HasExtendedColorDisplay and WebKit renders page tiles into 10-bit surfaces
    # ('w30r', 'b3a8') that this kernel does not provide: Safari pages stay blank.
    if product_props:
        product_props = [(k, cstr('sRGB') if k == 'artwork-display-gamut' else v) for k, v in product_props]
    # /product/haptics: MobileGestalt's only haptics capability source.  Only
    # the haptics child is copied; camera/facetime would describe hardware we
    # do not have (and mediaserverd would try to use it).
    product_children = []
    # Keep the old-ADT control image available while isolating the
    # /product/haptics startup regression on marble.
    if os.environ.get('MARBLE_ADT_HAPTICS', '1') != '0':
        haptic_props = d22ap_product_child('haptics')
        if haptic_props is not None:
            product_children.append(node('haptics', [ph()] + haptic_props))
    # /product/audio, added because of a measurement rather than a guess: with
    # the 0049 userspace-query tracer switched on for the first time (it had
    # always been off, marbleiolog=-), mediaserverd resolves
    #   IODeviceTree:/product        -> IOPlatformDevice   (294 times)
    #   IODeviceTree:/product/audio  -> none               (3 times)
    # in ring-ep2.txt/ring-ep3.txt, and the real D22AP tree does have that child:
    # product's children are camera, facetime, maps, haptics, audio, and audio
    # carries exactly two properties, 'wireless-splitter' and
    # 'supports-always-listening'.  They are copied verbatim, not invented.
    #
    # The risk is the one the comment above already names: a capability we
    # advertise is a capability mediaserverd may try to use, and we have neither
    # a wireless splitter nor always-listening here.  That is why this sits behind
    # its own switch - with MARBLE_ADT_AUDIO=0 the image is byte-for-byte the one
    # that produced ring-ep3.txt, so a change in the client's behaviour can be
    # attributed to this node and to nothing else.
    if os.environ.get('MARBLE_ADT_AUDIO', '1') != '0':
        audio_props = d22ap_product_child('audio')
        if audio_props is not None:
            product_children.append(node('audio', [ph()] + audio_props))
    product = [node('product', [ph()] + product_props, product_children)] if product_props else []

    # Identity of the iPhone X whose userland runs here: compatible[0] is
    # hw.model/hw.target (D22AP), model is hw.machine/hw.product
    # (iPhone10,3). 'xiaomi,marble' and qcom,kryo470 stay because the
    # MarblePlatformExpert and CPU IONameMatch still use them.
    # IOPlatformExpert publishes IOPlatformSerialNumber from these two
    # strings; iOS reads them for "About this iPhone".  Do NOT put a real
    # iPhone's serial in the repo: override at build time with
    # D22AP_SERIAL=... D22AP_MLB=... and keep it out of git.
    serial = os.environ.get('D22AP_SERIAL', 'F17WD3N5JCL7')
    mlb = os.environ.get('D22AP_MLB', 'C07W9K3M5P8T')
    return node('device-tree', [
        ph(),
        ('compatible', cstr('D22AP') + cstr('iPhone10,3') + cstr('xiaomi,marble') + cstr('xiaomi,marble') + cstr('qcom,sm7475') + cstr('AppleARM')),
        ('model', cstr('iPhone10,3')),
        ('target-type', cstr('D22')),
        ('target-sub-type', cstr('D22AP')),
        ('manufacturer', cstr('Apple Inc.')),
        ('serial-number', cstr(serial)),
        ('mlb-serial-number', cstr(mlb)),
        ('#address-cells', u32(2)),
        ('#size-cells', u32(2)),
    ], [chosen, defaults, cpus, arm_io, fbcon, buttons] + product + ([] if qemu else [ufs]))


if __name__ == '__main__':
    root = build(qemu='--qemu' in sys.argv, highmem='--highmem' in sys.argv,
                 native='--native' in sys.argv, midmem='--midmem' in sys.argv)
    blob = adt.serialize(root)
    open(sys.argv[1], 'wb').write(blob)
    if '--dump' in sys.argv:
        adt.dump(adt.parse(blob)[0])
    print(f'{sys.argv[1]}: {len(blob)} bytes', file=sys.stderr)

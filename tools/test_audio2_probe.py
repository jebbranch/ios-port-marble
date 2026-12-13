#!/usr/bin/env python3
"""Replay the changed XNU files and host-test the actual IOAudio2 probe methods."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / 'xnu/patches'
AUDIO = Path('iokit/Kernel/arm/hid/MarbleAudioProbe.cpp')
GLINK = Path('bsd/dev/marble_glink.c')
IOUC = Path('iokit/Kernel/IOUserClient.cpp')
DEVFS = Path('bsd/miscfs/devfs/devfs_vnops.c')


def replay(src, temp):
    for path in (GLINK, IOUC, DEVFS):
        file = temp / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(subprocess.check_output(['git', '-C', src, 'show', '44dae34:' + str(path)]))
    for patch in sorted(PATCHES.glob('*.patch')):
        # The dxb tree has local GLINK overlays. Rebuild the probe from its
        # first patch and apply the new diagnostics to the built dxb baseline.
        if patch.name < '0368' and ('+++ b/' + str(AUDIO)).encode() not in patch.read_bytes():
            continue
        if not any(('+++ b/' + str(p)).encode() in patch.read_bytes() for p in (GLINK, IOUC, AUDIO, DEVFS)):
            continue
        args = ['git', 'apply', '-p1', *['--include=' + str(p) for p in (GLINK, IOUC, AUDIO, DEVFS)]]
        subprocess.run([*args, '--check', patch], cwd=temp, check=True)
        subprocess.run([*args, patch], cwd=temp, check=True)
        print('replay', patch.name, patch.read_bytes().count(b'\n@@ '), 'hunks')
    for path in (GLINK, IOUC, AUDIO, DEVFS):
        subprocess.run(['diff', '-q', src / path, temp / path], check=True)


def check(temp, name, program, compiler='clang++'):
    path = temp / name
    args = [compiler, '-std=c++17' if compiler.endswith('++') else '-std=c11',
            '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c++' if compiler.endswith('++') else 'c', '-']
    subprocess.run([*args, '-fsyntax-only'], input=program, text=True, check=True)
    subprocess.run([*args, '-fsanitize=address,undefined', '-o', path], input=program, text=True, check=True)
    subprocess.run([path], check=True)


def reset_test(temp):
    source = (temp / GLINK).read_text()
    start = source.index('\t(void)PE_parse_boot_argn("marbleglink"', source.index('\nmarble_glink_probe(void)'))
    stop = source.index('\tprintf("MARBLE GLINK: ===== minimal', start)
    check(temp, 'isolation', r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
static int glink, audio2, rb;
static int PE_parse_boot_argn(const char *key, int *out, int length) {
    assert(length == sizeof(*out));
    if (!strcmp(key, "marbleglink")) *out = glink;
    else if (!strcmp(key, "marbleaudioprobe")) *out = audio2;
    else if (!strcmp(key, "marblereboot")) *out = rb;
    else assert(0);
    return 1;
}
static int result;
static void run(void) {
    int enabled = 0;
''' + source[start:stop] + r'''
    result = 1; return;
out: result = 2;
}
int main(void) {
    for (glink=0;glink<=1;glink++) for (audio2=0;audio2<=2;audio2++) for (rb=0;rb<=2;rb++) {
        result = 0; run();
        assert(result == (glink ? 1 : (audio2==1 && rb==1 ? 2 : 0)));
    }
    puts("PASS: 18 isolation combinations");
}
''', 'clang')


def probe_test(temp):
    src = (temp / AUDIO).read_text()
    vm = (temp / IOUC).read_text()

    def piece(begin, end):
        i = src.index(begin)
        return src[i:src.index(end, i)]

    start = vm.index('\t/* clientMemoryForType only supplies a descriptor.')
    vm_log = vm[start:vm.index('#endif', start)]
    check(temp, 'mapping', r'''
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
using UInt32 = uint32_t;
using IOOptionBits = uint32_t;
using io_user_reference_t = uint64_t;
// The host SDK defines the userspace port name. XNU uses an ipc_port pointer.
using test_kernel_port = int*;
#define mach_port_t test_mach_port_t
using mach_port_t = test_kernel_port;
using task_t = int;
using IOReturn = int;
using wait_result_t = int;
#define thread_t test_thread_t
using thread_t = int;
constexpr int KERN_SUCCESS = 0;
static bool fail_thread;
static std::vector<void*> pending;
static int kernel_thread_start(void (*)(void*,int),void *owner,thread_t *th) {
    if (fail_thread) return -1;
    *th=1;
    pending.push_back(owner);
    return 0;
}
static void thread_deallocate(int th) { assert(th==1); }
static void IOSleep(unsigned);
struct IOExternalMethodArguments {
    unsigned scalarInputCount=0, scalarOutputCount=0, structureInputSize=0, structureOutputSize=0;
    uint64_t *scalarInput=nullptr, *scalarOutput=nullptr;
};
struct IOExternalMethodDispatch {};
struct OSObject {};
struct OSDictionary {};
constexpr int kIOReturnSuccess=0, kIOReturnUnsupported=1, kIOReturnNotReady=2,
              kIOReturnBadArgument=3, kIOReturnNoMemory=4;
constexpr int kIOMemoryKernelUserShared=0x10000, kIODirectionInOut=3, page_size=16384;
#define MACH_PORT_NULL nullptr
#define IPC_PORT_DEAD ((mach_port_t)~uintptr_t(0))
static std::string log_text;
void marble_log_append(const char *str, int size) { log_text.append(str,size); }
#define IOLog(...) do { if (false) std::printf(__VA_ARGS__); } while (0)
static bool enabled = true, fail_alloc = false;
static int live = 0;
static int task_pid(task_t task) { return task; }
static int current_task() { return 30; }
static bool marble_audio_probe_enabled() { return enabled; }
struct IOBufferMemoryDescriptor {
    std::vector<uint8_t> data;
    int refs=1;
    static IOBufferMemoryDescriptor *withOptions(unsigned flags, size_t length, unsigned align) {
        assert(flags == (kIODirectionInOut | kIOMemoryKernelUserShared) && align == page_size);
        if (fail_alloc) return nullptr;
        ++live;
        return new IOBufferMemoryDescriptor{std::vector<uint8_t>(length)};
    }
    void *getBytesNoCopy() { return data.data(); }
    size_t getSize() { return data.size(); }
    size_t getLength() { return data.size(); }
    void retain() { ++refs; }
    void release() { assert(refs>0); if (--refs == 0) { --live; delete this; } }
};
using IOMemoryDescriptor = IOBufferMemoryDescriptor;
struct IOUserClient {
    const char *uid="Speaker", *className="IOAudio2DeviceUserClient";
    bool inactive=false;
    unsigned refs=1;
    void retain() { ++refs; }
    void release() { assert(refs>1); --refs; }
    int externalMethod(unsigned s,IOExternalMethodArguments*,IOExternalMethodDispatch*,OSObject*,void*) {
        return s>6 ? kIOReturnUnsupported : kIOReturnSuccess;
    }
    bool initWithTask(task_t,void*,UInt32,OSDictionary*) { return true; }
    void releaseNotificationPort(mach_port_t p) { assert(p && *p>0); --*p; }
    void free() {}
    void terminate() { inactive=true; }
    bool isInactive() { return inactive; }
    const char *getName() { return className; }
    const char *getClassName() { return className; }
    IOUserClient *getMetaClass() { return this; }
};
const char *marble_audio_provider_uid(IOUserClient *c) { return c->uid; }
struct MarbleAudioUCBase: IOUserClient {
    int fPid;
    IOBufferMemoryDescriptor *fStatusBuffer, *fPCMBuffer;
    unsigned fWatchClosed=0, fStreamActive=0;
    static void watchSpeaker(void*,int);
    int externalMethod(unsigned,IOExternalMethodArguments*,IOExternalMethodDispatch*,OSObject*,void*);
    bool initWithTask(task_t,void*,UInt32,OSDictionary*);
    IOReturn clientMemoryForType(UInt32,IOOptionBits*,IOMemoryDescriptor**);
    void free();
};
struct IOAudio2DeviceUserClient: MarbleAudioUCBase {
    mach_port_t fNotifyPort=nullptr;
    io_user_reference_t fNotifyRef=0;
    IOReturn registerNotificationPort(mach_port_t,UInt32,io_user_reference_t);
    IOReturn clientClose();
    IOReturn a2Active(void*,void*,void*,void*,void*);
    void free();
};
static void vm_result(IOUserClient *client, unsigned memory_type, task_t into_task,
                      IOMemoryDescriptor *map) {
''' + vm_log + '\n}\n#define MARBLE_AUDIO_OPEN_LIMIT 8\n' + piece('#define MARBLE_AUDIO2_STREAM_ID', '/*\n * Defined at the bottom') + \
        piece('static unsigned gMarbleA2WatchCount', 'IOReturn\nMarbleAudioUCBase::registerNotificationPort') + \
        piece('IOReturn\nMarbleAudioUCBase::clientMemoryForType', 'IOReturn\nMarbleAudioUCBase::clientClose') + \
        piece('IOReturn\nIOAudio2DeviceUserClient::registerNotificationPort', 'IOReturn\nIOAudio2DeviceUserClient::a2Start') + \
        piece('IOReturn\nIOAudio2DeviceUserClient::a2Active', '/* scalar in/out counts') + r'''
static IOAudio2DeviceUserClient *observed;
static unsigned sleeps;
static void IOSleep(unsigned ms) {
    assert(ms==4 && observed);
    auto &pcm=observed->fPCMBuffer->data;
    switch(++sleeps) {
        case 1: observed->a2Active((void*)200,(void*)1,nullptr,nullptr,nullptr);
                observed->fStatusBuffer->data[32]=7; pcm[1]=0x80; break;
        case 2: pcm[1]=0; break;
        case 3: observed->a2Active((void*)200,nullptr,nullptr,nullptr,nullptr);
                observed->clientClose(); break;
        default: assert(false);
    }
}
int main() {
    IOAudio2DeviceUserClient a,b;
    assert(a.initWithTask(30,nullptr,0,nullptr) && b.initWithTask(31,nullptr,0,nullptr));
    assert(a.fStatusBuffer!=b.fStatusBuffer && a.fStatusBuffer->getSize()==65536);
    int p=2,q=1;
    assert(a.registerNotificationPort(&p,0,0x100000029ull)==0 && a.fNotifyRef==0x100000029ull);
    assert(a.registerNotificationPort(&q,1,0)==kIOReturnUnsupported && a.fNotifyPort==&p);
    assert(a.registerNotificationPort(IPC_PORT_DEAD,0,0)==kIOReturnBadArgument);
    assert(a.registerNotificationPort(&p,0,42)==0 && p==1);
    assert(a.registerNotificationPort(&q,0,43)==0 && p==0);
    assert(a.registerNotificationPort(nullptr,0,44)==0 && a.fNotifyRef==0 && q==0);
    IOOptionBits opts=37;
    IOMemoryDescriptor *mem=nullptr;
    for (unsigned i: {0u,1u}) {
        assert(a.clientMemoryForType(i,&opts,&mem)==0 && !opts && mem==a.fStatusBuffer);
        mem->release();
    }
    for (unsigned i: {2u,0x10000000u,0x10000064u,0x100000c9u,0x200000c8u,0xffffffffu})
        assert(a.clientMemoryForType(i,&opts,&mem)==kIOReturnUnsupported);
    constexpr unsigned type=0x100000c8;
    for (const char *uid: {"Codec","Hawking","Actuator","Loopback","AppleAOPAudioController"}) {
        b.uid=uid;
        assert(b.clientMemoryForType(type,&opts,&mem)==kIOReturnUnsupported && !b.fPCMBuffer);
    }
    assert(a.clientMemoryForType(type,&opts,nullptr)==kIOReturnUnsupported);
    enabled=false;
    assert(a.clientMemoryForType(type,&opts,&mem)==kIOReturnUnsupported);
    assert(a.registerNotificationPort(nullptr,0,0)==kIOReturnNotReady);
    enabled=true;
    fail_alloc=true;
    assert(a.clientMemoryForType(type,&opts,&mem)==kIOReturnNoMemory && !a.fPCMBuffer);
    fail_alloc=false;
    assert(a.clientMemoryForType(type,&opts,&mem)==0 && mem->getSize()==2048 && !opts);
    auto *pcm=mem;
    mem->release();
    assert(a.clientMemoryForType(type,nullptr,&mem)==0 && mem==pcm && pcm->refs==2);
    assert(pending.size()==1 && a.refs==2 && pending.front()==&a);
    b.uid="Speaker";
    IOMemoryDescriptor *other=nullptr;
    assert(b.clientMemoryForType(type,nullptr,&other)==0 && other!=pcm);
    other->release();
    assert(gMarbleA2WatchCount==2 && b.refs==2);
    IOAudio2DeviceUserClient c;
    assert(c.initWithTask(32,nullptr,0,nullptr));
    assert(c.clientMemoryForType(type,&opts,&other)==0 && c.refs==1);
    assert(log_text.find("unavailable pid=32 count=3")!=std::string::npos);
    other->release(); c.free(); other=b.fPCMBuffer;
    IOExternalMethodArguments args;
    assert(a.externalMethod(10,&args,nullptr,nullptr,nullptr)==kIOReturnUnsupported);
    assert(log_text.find("pid=30 sel=10 sin=0 sout=0 in=0 out=0 rc=0x1")!=std::string::npos);
    log_text.clear();
    vm_result(&a,type,30,pcm);
    assert(log_text.find("target_pid=30 current=1 type=0x100000c8 ok=1 bytes=2048")!=std::string::npos);
    vm_result(&a,type,31,nullptr);
    assert(log_text.find("target_pid=31 current=0 type=0x100000c8 ok=0 bytes=0")!=std::string::npos);
    log_text.clear();
    b.className="other";
    vm_result(&b,type,31,other);
    marble_audio2_pcm_stop_witness(nullptr);
    assert(log_text.empty());
    marble_audio2_pcm_stop_witness(pcm);
    assert(log_text.find("nonzero=0 peak=0 hash=0xd2063dc5")!=std::string::npos);
    pcm->data[1]=0x80;
    pcm->data.back()=0x7f;
    marble_audio2_pcm_stop_witness(pcm);
    assert(log_text.find("nonzero=2 peak=32768")!=std::string::npos);
    assert(other->data[1]==0 && pcm->data[1]==0x80);
    p=q=1;
    assert(a.registerNotificationPort(&p,0,29)==0 && b.registerNotificationPort(&q,0,30)==0);
    log_text.clear();
    pcm->data[1]=pcm->data.back()=0;
    observed=&a;
    a.watchSpeaker(&a,0);
    assert(!p && a.isInactive() && a.refs==1 && gMarbleA2WatchCount==1);
    assert(log_text.find("exit pid=30 reads=3 active=2 nz=1 changes=2 peak=32768 status=0x10")!=std::string::npos);
    assert(log_text.find("nonzero=0 peak=0 hash=0xd2063dc5")!=std::string::npos);
    assert(b.clientClose()==0);
    b.watchSpeaker(&b,0);
    assert(b.refs==1 && gMarbleA2WatchCount==0 && sleeps==3);
    IOAudio2DeviceUserClient d;
    fail_thread=true;
    assert(d.initWithTask(33,nullptr,0,nullptr));
    assert(d.clientMemoryForType(type,&opts,&other)==0 && d.refs==1 && gMarbleA2WatchCount==0);
    other->release(); d.free();
    assert(log_text.find("unavailable pid=33 count=1")!=std::string::npos);
    assert(a.registerNotificationPort(nullptr,0,0)==kIOReturnNotReady);
    a.free(); b.free();
    assert(!q && live==1 && pcm->refs==1);
    pcm->release();
    assert(!live);
    puts("PASS: ports, mapping, isolation, selector results, transient S16, observer limits and cleanup");
}
''')


def format_test(temp):
    src = (temp / AUDIO).read_text()
    begin = src.index('#define MARBLE_FIXED_48K')
    end = src.index('const char *\nMarbleAudioDevice::marbleDeviceUID', begin)
    constants = src[src.index('#define MARBLE_AUDIO2_STREAM_ID'):src.index('class MarbleAudioDevice;')]
    check(temp, 'format', r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
#define marble_a2_log(...) std::printf(__VA_ARGS__)
static int live, fail, calls;
static bool available() { return ++calls != fail; }
struct Object {
    unsigned refs=1;
    Object() { ++live; }
    virtual ~Object() { --live; }
    void retain() { ++refs; }
    void release() { assert(refs); if (!--refs) delete this; }
};
struct OSNumber: Object {
    uint64_t value; unsigned width;
    OSNumber(uint64_t v,unsigned w):value(v),width(w) {}
    static OSNumber *withNumber(uint64_t v,unsigned w) {
        return available()?new OSNumber(v,w):nullptr;
    }
};
struct OSDictionary: Object {
    std::map<std::string,Object*> fields;
    static OSDictionary *withCapacity(unsigned) { return available()?new OSDictionary:nullptr; }
    bool setObject(const char *name,Object *v) {
        if (!available()) return false;
        assert(v && fields.emplace(name,v).second); v->retain(); return true;
    }
    ~OSDictionary() override { for(auto &item:fields) item.second->release(); }
    uint64_t number(const char *key,unsigned width=32) {
        auto n=dynamic_cast<OSNumber*>(fields.at(key)); assert(n && n->width==width); return n->value;
    }
};
struct OSArray: Object {
    std::vector<Object*> items;
    static OSArray *withCapacity(unsigned) { return available()?new OSArray:nullptr; }
    bool setObject(Object *v) {
        if (!available()) return false;
        assert(v); items.push_back(v); v->retain(); return true;
    }
    ~OSArray() override { for(auto item:items) item->release(); }
};
struct IOService: OSDictionary {
    bool setProperty(const char *key,Object *v) { return setObject(key,v); }
    bool setProperty(const char *,const char *) { return available(); }
    bool setProperty(const char *key,uint64_t v,unsigned w) {
        OSNumber *n=OSNumber::withNumber(v,w); if (!n) return false;
        bool ok=setObject(key,n); n->release(); return ok;
    }
};
''' + constants + src[begin:end] + r'''
int main() {
    {
        IOService d;
        assert(marble_publish_streams(&d));
        auto streams=dynamic_cast<OSArray*>(d.fields.at("output streams"));
        assert(streams && streams->items.size()==1 && d.number("io buffer frame size")==512);
        auto s=dynamic_cast<OSDictionary*>(streams->items.front());
        assert(s && s->number("stream ID")==200 && s->number("starting channel")==1);
        auto cur=dynamic_cast<OSDictionary*>(s->fields.at("current format"));
        auto list=dynamic_cast<OSArray*>(s->fields.at("available formats"));
        assert(list && list->items.size()==1);
        auto range=dynamic_cast<OSDictionary*>(list->items.front());
        for(auto f:{cur,range}) {
            assert(f && f->number("channels per frame")==2 && f->number("bits per channel")==16);
            assert(f->number("bytes per packet")==4 && f->number("frames per packet")==1);
            assert(f->number("format flags")==12 && f->number("format ID")==0x6c70636d);
            assert(f->number("bytes per frame")*d.number("io buffer frame size")==2048);
        }
        assert(cur->fields.size()==8 && cur->number("sample rate",64)==(48000ull<<32));
        assert(range->fields.size()==9 && range->number("min sample rate",64)==cur->number("sample rate",64));
        assert(range->number("max sample rate",64)==d.number("sample rate",64));
    }
    int total=calls;
    for (fail=1;fail<=total;fail++) {
        assert(!live); calls=0;
        IOService d;
        assert(!marble_publish_streams(&d) && !d.fields.count("output streams"));
    }
    assert(!live);
    std::printf("PASS: current/ranged S16 stereo and %d allocation/insertion failures\n",total);
}
''')


def legacy_lookup_test(temp):
    src = (temp / DEVFS).read_text()
    begin = src.index('static void\nmarble_audio2_sink_lookup')
    end = src.index('#endif', begin)
    check(temp, 'lookup', r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
enum { LOOKUP=0, ISLASTCN=1 };
struct componentname { unsigned cn_nameiop, cn_flags; int cn_namelen; const char *cn_nameptr; };
struct proc { int pid; };
static int enabled, lines;
static int proc_pid(struct proc *p) { return p->pid; }
static void PE_parse_boot_argn(const char *k,int *v,int size) {
    assert(!strcmp(k,"marbleaudioprobe") && size==sizeof(*v)); *v=enabled;
}
void marble_log_append(const char *line,int len) {
    assert(len>0 && (size_t)len==strlen(line));
    assert(strstr(line,"pid=28 sink=speaker found=0") || strstr(line,"pid=28 sink=audio found=1"));
    ++lines;
}
''' + src[begin:end] + r'''
int main(void) {
    struct proc p={28};
    struct componentname c={LOOKUP,ISLASTCN,14,"marble-speaker"};
    marble_audio2_sink_lookup(&c,&p,0);
    enabled=1; marble_audio2_sink_lookup(&c,NULL,0);
    c.cn_flags=0; marble_audio2_sink_lookup(&c,&p,0);
    c.cn_flags=ISLASTCN; c.cn_nameiop=1; marble_audio2_sink_lookup(&c,&p,0);
    c.cn_nameiop=LOOKUP; c.cn_namelen=13; marble_audio2_sink_lookup(&c,&p,0);
    c.cn_namelen=14; c.cn_nameptr="marble-otherxx"; marble_audio2_sink_lookup(&c,&p,0);
    assert(!lines);
    c.cn_nameptr="marble-speaker"; marble_audio2_sink_lookup(&c,&p,0);
    assert(lines==1);
    c.cn_nameptr="marble-audio"; c.cn_namelen=12;
    for(int i=0;i<32;i++) marble_audio2_sink_lookup(&c,&p,1);
    assert(lines==16);
    puts("PASS: two exact legacy names, command gate, PID, length and report cap");
}
''', 'clang')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='marble-audio2-') as dirname:
        temp = Path(dirname)
        replay(args.source.resolve(), temp)
        reset_test(temp)
        probe_test(temp)
        format_test(temp)
        legacy_lookup_test(temp)


if __name__ == '__main__':
    main()

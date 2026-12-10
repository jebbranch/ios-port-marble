/* SPDX-License-Identifier: MIT */
#include "NativeAdrenoVm.h"
#include "NativeAdrenoSubmit.h"
#include "NativeAdrenoVmAlias.h"
extern "C" volatile uint32_t native_adreno_trace_stage;
extern "C" {extern volatile uint32_t native_adreno_recovery[8];}
extern "C" {uint64_t native_adreno_fault_address;}
/* Every buffer mapped or unmapped recently, across all process VMs: a fault address can name a
 * buffer that is live in another process's table, or one released a moment ago. The fault addresses
 * seen so far are a 256 MiB-aligned base plus a fixed offset, so each entry is checked against the
 * raw address, the low 32 bits, and the 256 MiB-aligned base the offset implies. */
/* Address spaces by ASID, for the case where the bank is running someone else's table: the fault
 * is real, but the VM that noticed it is not the owner, and checking the wrong VM's mappings is
 * why earlier scans found nothing. No VM pointers are kept, only what the walk needs. */
struct NativeAdrenoGlobalMap {uint32_t asid;uint32_t live;uint64_t iova,bytes;};
static NativeAdrenoGlobalMap g_gmap[1024];
static uint32_t g_gmapAt;
static void NativeAdrenoGlobalMapAdd(unsigned asid,uint64_t iova,uint64_t bytes)
{
    for(uint32_t i=0;i<1024;++i) {
        if(g_gmap[i].live)continue;
        g_gmap[i].asid=asid;g_gmap[i].iova=iova;g_gmap[i].bytes=bytes;g_gmap[i].live=1;return;
    }
    NativeAdrenoGlobalMap &r=g_gmap[g_gmapAt++%1024];
    r.asid=asid;r.iova=iova;r.bytes=bytes;r.live=1;
}
static void NativeAdrenoGlobalMapRemove(uint64_t iova)
{
    for(uint32_t i=0;i<1024;++i)
        if(g_gmap[i].live && g_gmap[i].iova==iova) {g_gmap[i].live=0;return;}
}
static void NativeAdrenoOwnerCheck(unsigned asid,uint64_t far)
{
    const uint64_t forms[3]={far,far&UINT64_C(0xffffffff),far&~UINT64_C(0xfffffff)};
    unsigned owned=0,hit=0;
    for(uint32_t i=0;i<1024;++i) {
        const NativeAdrenoGlobalMap &m=g_gmap[i];
        if(!m.live || m.asid!=asid)continue;
        ++owned;
        for(unsigned f=0;f<3;++f)
            if(forms[f]>=m.iova && forms[f]<m.iova+m.bytes) {
                ++hit;
                IOLog("MARBLE OWNER: asid=%u form=%u far=%#llx iova=%#llx bytes=%llu\n",
                    asid,f,(unsigned long long)far,(unsigned long long)m.iova,(unsigned long long)m.bytes);
            }
    }
    IOLog("MARBLE OWNER: asid=%u live=%u hits=%u far=%#llx\n",asid,owned,hit,(unsigned long long)far);
}

struct NativeAdrenoRangeRecord {void *vm;uint64_t iova,bytes;uint32_t kind;}; /* kind 1 map, 2 unmap */
static NativeAdrenoRangeRecord g_rangeRing[64];
static uint32_t g_rangeRingAt;
static void NativeAdrenoRecordRange(void *vm,uint64_t iova,uint64_t bytes,uint32_t kind)
{
    NativeAdrenoRangeRecord &r=g_rangeRing[g_rangeRingAt++%64];
    r.vm=vm;r.iova=iova;r.bytes=bytes;r.kind=kind;
}
void NativeAdrenoVm::scanContentsForFault()
{
    if(!last_fault_)return;
    const uint32_t lo=(uint32_t)last_fault_,hi=(uint32_t)(last_fault_>>32);
    size_t budget=UINT32_C(32)<<20;   /* words: 128 MiB, so a fault does not sit behind a long walk */
    unsigned logged=0;size_t scanned=0,buffers=0;
    for(size_t i=0;mappings_ && i<high_ && budget && logged<32;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory)continue;
        const volatile uint32_t *p=static_cast<const volatile uint32_t *>(m.memory->mapping());
        if(!p)continue;
        const size_t words=(size_t)(m.memory->bytes()/4);
        ++buffers;
        for(size_t k=0;k<words && budget && logged<32;++k,--budget) {
            ++scanned;
            if(p[k]!=lo)continue;
            ++logged;
            IOLog("MARBLE CONTENT: iova=%#llx off=%#llx value=%#x next=%#x\n",(unsigned long long)m.iova,
                (unsigned long long)(k*4),(unsigned)p[k],(unsigned)(k+1<words?p[k+1]:0));
            if(k+1<words && p[k+1]==hi)
                IOLog("MARBLE CONTENT PAIR: iova=%#llx off=%#llx value=%#llx before=%#x after=%#x\n",
                    (unsigned long long)m.iova,(unsigned long long)(k*4),(unsigned long long)last_fault_,
                    (unsigned)(k?p[k-1]:0),(unsigned)(k+2<words?p[k+2]:0));
        }
    }
    IOLog("MARBLE CONTENT SCAN: buffers=%zu words=%zu hits=%u far=%#llx budget_left=%zu\n",
        buffers,scanned,logged,(unsigned long long)last_fault_,budget);
}

static void NativeAdrenoReportRangeMatches(void *self,uint64_t fault)
{
    const uint64_t forms[4]={fault,fault&UINT64_C(0xffffffff),
        fault&~UINT64_C(0xfffffff),(fault&UINT64_C(0xffffffff))&~UINT64_C(0xfffffff)};
    for(unsigned k=0;k<64;++k) {
        const NativeAdrenoRangeRecord &r=g_rangeRing[k];
        if(!r.bytes)continue;
        for(unsigned f=0;f<4;++f) {
            if(forms[f]<r.iova || forms[f]>=r.iova+r.bytes)continue;
            IOLog("MARBLE RANGE MATCH: far=%#llx form=%u kind=%u samevm=%u iova=%#llx bytes=%llu\n",
                (unsigned long long)fault,f,(unsigned)r.kind,(unsigned)(r.vm==self),
                (unsigned long long)r.iova,(unsigned long long)r.bytes);
        }
    }
}
extern "C" {int (*native_adreno_dram_read32)(uint64_t,uint32_t *);int (*native_adreno_cached_read32)(uint64_t,uint32_t *);
    int (*native_adreno_line_audit)(uint64_t,size_t,uint32_t *,uint32_t *);}
#include <string.h>
#include <IOKit/IOLib.h>
/* 1 once the board proved the GPU's cacheable inner-shareable accesses coherent with the CPU's caches in both directions (the A740's
 * ADRENO_QUIRK_HAS_CACHED_COHERENT behind the dma-coherent GPU SMMU, which Linux maps with IOMMU_CACHE): a mapping with write-back
 * attributes then needs no CPU cache maintenance. 0 keeps every mapping maintained as before. Counters: maintenance passes skipped for
 * coherent mappings at map, unmap, submission and completion. */
extern "C" {volatile uint32_t native_adreno_io_coherent;volatile uint32_t native_adreno_coherent_skips[4];}
static bool coherentMapping(unsigned writeback) {return writeback && native_adreno_io_coherent;}
/* GPU-written imports (render targets) are mapped non-coherent (the GPU stopped inside its end-of-pass clean writing them through
 * write-back mappings), and the CPU never touches their pixels while the GPU owns them: they were cleaned when mapped and need no
 * maintenance per submission, which cost about 60 ms per frame. */
static bool importedUntouched(const NativeAdrenoMemory *memory) {return memory->imported() && native_adreno_io_coherent;}
/* Mappings of one cache/shareability/privilege class may share pages; only pages shared across classes refuse. */
static unsigned aliasClass(unsigned permissions,unsigned writeback,unsigned shareability)
{return writeback|(shareability<<1)|((permissions&ArmSmmu4KPrivileged)?8u:0u);}
static bool validBinding(const NativeAdrenoVmRegion &r,unsigned upper)
{
    return r.tables && r.arena && r.state && !r.tables->quarantined() && r.tables->provider() &&
        r.arena->pages==r.tables->provider() && r.arena->upper_region==upper &&
        r.tables->provider()->find(r.tables->provider()->cookie,r.arena->config.table_physical) &&
        r.state->prepared && !r.state->poisoned && !r.state->tables.leaf_pages;
}
ArmSmmu4KLiveRegion NativeAdrenoVm::region(unsigned upper,const ArmSmmu4KRange *ranges,size_t count) const
{
    return {regions_[upper].arena,regions_[upper].state,ranges,count};
}
/* Board hook and per-phase time of the two table transactions, for the log: [0] map, [1] unmap; each row is count, the phases in order, the slowest call
 * and the bytes mapped (int-134: BoMap averaged 135 ms and the desktop crawled). */
extern "C" {uint64_t (*native_adreno_vm_now_us)(void)=nullptr;volatile uint64_t native_adreno_vm_phase_us[2][8];}
/* {count, us, spans} per kind: 0 map of driver memory, 1 import map without the alias pass, 2 import map with it, 3 unmap dropping its
 * pages from the TLB one by one, 4 unmap invalidating the ASID. */
extern "C" {volatile uint64_t native_adreno_vm_kind_us[5][3];}
namespace {
struct PhaseClock {
    uint64_t last=native_adreno_vm_now_us?native_adreno_vm_now_us():0,began=last;
    void lap(unsigned row,unsigned slot) {
        if(!native_adreno_vm_now_us)return;
        const uint64_t now=native_adreno_vm_now_us();native_adreno_vm_phase_us[row][slot]+=now-last;last=now;
    }
    uint64_t elapsed() const {return native_adreno_vm_now_us?native_adreno_vm_now_us()-began:0;}
    void done(unsigned row,uint64_t bytes) {
        if(!native_adreno_vm_now_us)return;
        const uint64_t total=native_adreno_vm_now_us()-began;
        native_adreno_vm_phase_us[row][0]+=1;native_adreno_vm_phase_us[row][7]+=bytes;
        if(total>native_adreno_vm_phase_us[row][6])native_adreno_vm_phase_us[row][6]=total;
    }
};
}
ArmSmmu4KStatus NativeAdrenoVm::observe() const
{
    ArmSmmu4KStreamResult routes;
    ArmSmmu4KStatus status=ArmSmmu4KObserveStreams(&io_,streams_,context_,&routes);if(status)return status;
    ArmSmmu4KLiveRegion lower=region(0),upper=region(1);ArmSmmu4KLiveResult audit;
    status=ArmSmmu4KLiveAuditContext(context_,lower.arena?&lower:nullptr,upper.arena?&upper:nullptr,&audit);
    if(status)return status;
    return ArmSmmu4KObserveStreams(&io_,streams_,context_,&routes);
}
/* Global policy, the context image and the owned routes only. The scan of every other slot for a conflicting route read each
 * SMR/S2CR of the SMMU twice per map and unmap (int-152: 0.75 ms a pass, 1.3 s of the 3.2 s of 807 maps); observe(), which
 * observeCheap runs every 64 operations, keeps that scan. */
ArmSmmu4KStatus NativeAdrenoVm::observeStreamsOnly() const
{
    ArmSmmu4KStreamResult routes;
    return ArmSmmu4KObserveOwnedStreams(&io_,streams_,context_,&routes);
}
/* Every 64th table operation scans the SMMU's routes for a conflict with the owned ones; the ones between read no SMMU register
 * before the table transaction (int-159: a map read the owned routes before and after its transaction, 0.4 ms of its 1.7 ms). The
 * tables are not walked here: attach proved them whole and each transaction proves what it changes (i557u: a whole walk of both
 * regions every 64th operation stalled a map 37 ms). */
ArmSmmu4KStatus NativeAdrenoVm::observeCheap()
{
    if(++since_audit_>=64) {
        since_audit_=0;
        ArmSmmu4KStreamResult routes;
        const ArmSmmu4KStatus status=ArmSmmu4KObserveStreams(&io_,streams_,context_,&routes);
        /* A global fault is the SMMU reporting an access from a stream no SMR matches (or a
         * bad context access), whose FSR/FAR/FAR the observation kept: name it here, because the
         * caller only carries the status. */
        if(status!=ArmSmmu4KSuccess) {
            last_fault_=routes.context.fault_address;
            IOLog("MARBLE SMMU OBSERVE: status=%#x global=%#x id0=%#x scr0=%#x ctx=%#x ctxfsr=%#x far=%#llx fsynr=%#x multi=%u wnr=%u\n",
                (unsigned)status,(unsigned)routes.global_fault,(unsigned)routes.id0,(unsigned)routes.scr0,
                (unsigned)routes.context.phase,(unsigned)routes.context.fault_status,
                (unsigned long long)routes.context.fault_address,(unsigned)routes.context.fault_syndrome,
                (unsigned)((routes.context.fault_status>>31)&1),(unsigned)((routes.context.fault_syndrome>>4)&1));
        }
        return status;
    }
    return ArmSmmu4KSuccess;
}
extern "C" IOReturn native_adreno_recover_now(void);
extern "C" int native_marble_adreno_cp_ib(uint64_t *base, uint32_t *remaining);
extern "C" int native_marble_adreno_cp_ib2(uint64_t *base, uint32_t *remaining);
extern "C" void NativeAdrenoCpPosDump(NativeAdrenoVm *vm,uint64_t base,uint32_t remaining);
extern "C" void native_marble_gpu_report(char *text, unsigned capacity);
extern "C" unsigned native_marble_adreno_report(char *text, unsigned capacity);
extern "C" void native_adreno_dump_ring_tables(void);
extern "C" {extern volatile uint64_t native_adreno_installed_table;}
extern "C" {extern volatile uint32_t native_adreno_table_switches[8];}

IOReturn NativeAdrenoVm::fail(ArmSmmu4KStatus status)
{
    /* A context fault is the board's GPU restart trigger (msm arm_smmu_context_fault then msm_gpu_recover),
     * not the end of the address space: restart the GPU here, where the fault is read, and keep this VM if it
     * came back. The caller's operation still fails (kIOReturnBusy), which its client retries. */
    if(status==ArmSmmu4KFault) {
        /* The stream that faulted is still the last one submitted: dump it (and the words sharing the
         * fault's low bits) before the restart replays anything. */
        /* One raw snapshot of the bank, taken before anything terminates the transaction or
         * restarts the GPU: FSR, FAR (both words), FSYNR0, TTBR0 (both words) and CONTEXTIDR. A
         * fault recorded only on the every-64th audit was a different event from the one handled
         * here, which made earlier logs assemble values from two faults. */
        {
            const uint64_t off=regions_[0].state?regions_[0].state->context_offset:0;
            if(off) {
                uint32_t fsr=0,lo=0,hi=0,syn=0,t0=0,t1=0,cid=0;
                (void)io_.read32(io_.cookie,(size_t)off+0x58,&fsr);
                (void)io_.read32(io_.cookie,(size_t)off+0x60,&lo);
                (void)io_.read32(io_.cookie,(size_t)off+0x64,&hi);
                (void)io_.read32(io_.cookie,(size_t)off+0x68,&syn);
                (void)io_.read32(io_.cookie,(size_t)off+0x20,&t0);
                (void)io_.read32(io_.cookie,(size_t)off+0x24,&t1);
                (void)io_.read32(io_.cookie,(size_t)off+0x34,&cid);
                const uint64_t far=(uint64_t)lo|((uint64_t)hi<<32);
                const uint64_t ttr=(uint64_t)t0|((uint64_t)t1<<32);
                /* Refresh on every fault that carries an address: keeping the first one forever
                 * made a later snapshot quote an earlier fault's FAR. */
                if(lo|hi)last_fault_=far;
                /* The bank's ASID, not ours: it names the address space the walk really used. */
                NativeAdrenoOwnerCheck((unsigned)((t1>>16)&UINT32_C(0xffff)),far);
                IOLog("MARBLE SNAP: fsr=%#x far=%#llx lo=%#x hi=%#x fsynr=%#x ttbr0=%#llx ttbr0_lo=%#x ttbr0_hi=%#x cidr=%#x vm=%#llx same=%u\n",
                    (unsigned)fsr,(unsigned long long)far,(unsigned)lo,(unsigned)hi,(unsigned)syn,
                    (unsigned long long)ttr,(unsigned)t0,(unsigned)t1,(unsigned)cid,
                    (unsigned long long)ttbr0(),(unsigned)(ttr==ttbr0()));
                /* Enumerating every bank aborts: a bank this client does not hold can be
                 * undecoded, and a read there faults the CPU (boot359/360 panicked in _read32).
                 * The bank's own TTBR0, read above, is the witness that matters: it names the
                 * table the hardware would walk, and MARBLE TABLE compares it with ours. */
                IOLog("MARBLE OWNER: bank_table=%#llx vm_table=%#llx asid=%u fsynr=%#x\n",
                    (unsigned long long)ttr,(unsigned long long)ttbr0(),asid(),(unsigned)syn);
            } else IOLog("MARBLE SNAP: no context offset\n");
        }
        native_adreno_fault_address=last_fault_;
        /* What each ring believes the CP last switched to, and the fence it had handed out: this
         * is the witness that separates "the switch never ran" from "the fault is later work". */
        native_adreno_dump_ring_tables();
        faultNeighborhood(last_fault_);
        NativeAdrenoReportRangeMatches(this,last_fault_);
        scanContentsForFault();
        NativeAdrenoFaultIbDump();
        /* Which page table the GPU was told to run: the fault landed in this VM's context, but with
         * table switching the bank's TTBR0 is whichever VM submitted last. If that is not this VM,
         * the address belongs to another process's table and the switch outran its fence. */
        IOLog("MARBLE TABLE: installed=%#llx vm=%#llx same=%u cp=%u cpu=%u made=%u freed=%u live=%u\n",
            (unsigned long long)native_adreno_installed_table,(unsigned long long)ttbr0(),
            (unsigned)(native_adreno_installed_table==ttbr0()),(unsigned)native_adreno_table_switches[0],
            (unsigned)native_adreno_table_switches[1],(unsigned)native_adreno_table_switches[2],
            (unsigned)native_adreno_table_switches[3],(unsigned)native_adreno_table_switches[4]);
        /* The routing table when the access faulted: which stream each slot matches and where it
         * points. A fault that belongs to another engine's stream shows up as a slot whose SID is
         * not one of this context's own. */
        {
            for(unsigned slot=0;slot<8;++slot) {
                uint32_t smr=0,s2cr=0;
                if(io_.read32(io_.cookie,0x800+4*slot,&smr)||io_.read32(io_.cookie,0xc00+4*slot,&s2cr))break;
                IOLog("MARBLE SMR: slot=%u smr=%#x s2cr=%#x\n",slot,smr,s2cr);
            }
        }
        /* What the command processor was executing when the access faulted: its current indirect
         * buffer and how much remains, then the start of that buffer. A fault address that is
         * absent from every submitted stream belongs to a command this buffer names. */
        {
            uint64_t base=0;uint32_t remaining=0;
            if(native_marble_adreno_cp_ib(&base,&remaining) && base) {
                IOLog("MARBLE FAULT CP: ib=%#llx rem=%u\n",(unsigned long long)base,(unsigned)remaining);
                NativeAdrenoCpPosDump(this,base,remaining);
                /* With the transaction stalled, the start of the IB the CP was running is the
                 * stream that issued the fault; print enough of it to name the pass. */
                {
                    static uint32_t starts;
                    if(starts<2 && !(base&3)) {
                        ++starts;
                        uint32_t words[128];
                        if(peekWords(base,words,128)==kIOReturnSuccess)
                            for(size_t k=0;k<128;k+=4)
                                IOLog("MARBLE CPSTART%zu: %08x %08x %08x %08x\n",k,words[k],words[k+1],words[k+2],words[k+3]);
                    }
                }
            }
            {
                char text[256]={0};
                if(native_marble_adreno_report(text,sizeof(text)))
                    IOLog("MARBLE FAULT GPU: %s\n",text);
            }
            uint64_t base2=0;uint32_t remaining2=0;
            if(native_marble_adreno_cp_ib2(&base2,&remaining2) && base2) {
                IOLog("MARBLE FAULT CP2: ib=%#llx rem=%u\n",(unsigned long long)base2,(unsigned)remaining2);
                NativeAdrenoCpPosDump(this,base2,remaining2);
                /* The second buffer is not one of the submitted streams, so scan it where it lies:
                 * a sub-IB that only names the fault address would otherwise stay invisible. */
                uint32_t words[64];unsigned hits=0;
                for(uint64_t at=0;at<0x4000 && hits<16;at+=sizeof(words)) {
                    if(peekWords(base2+at,words,64)!=kIOReturnSuccess)break;
                    for(size_t k=0;k<64 && hits<16;++k) {
                        const uint32_t w=words[k];
                        if(w==UINT32_C(0xc002c000)||(w&UINT32_C(0xfffff))==UINT32_C(0x2c000)) {
                            ++hits;
                            IOLog("MARBLE IB2 HIT: off=%llu value=%#x\n",(unsigned long long)(at+4*k),w);
                        }
                    }
                }
            }
        }
        /* Where the fault address sits in this VM: inside a mapping, and if not, how far from the
         * nearest one on either side and what the whole mapped range is. A wild pointer and a
         * released buffer look different here. */
        if(last_fault_) {
            const Mapping *inside=nullptr,*below=nullptr,*above=nullptr;
            uint64_t low=0,high_iova=0;size_t live=0;
            for(size_t i=0;mappings_ && i<high_;++i) {
                const Mapping &m=mappings_[i];
                if(!m.memory)continue;
                const uint64_t bytes=m.memory->bytes();
                ++live;
                if(!low || m.iova<low)low=m.iova;
                if(m.iova+bytes>high_iova)high_iova=m.iova+bytes;
                if(last_fault_>=m.iova && last_fault_<m.iova+bytes)inside=&m;
                if(m.iova<=last_fault_ && (!below || m.iova>below->iova))below=&m;
                if(m.iova>last_fault_ && (!above || m.iova<above->iova))above=&m;
            }
            IOLog("MARBLE VM MAPS: live=%zu low=%#llx high=%#llx far=%#llx inside=%u below=%#llx+%llu above=%#llx\n",
                live,(unsigned long long)low,(unsigned long long)high_iova,(unsigned long long)last_fault_,
                inside?1u:0u,(unsigned long long)(below?below->iova:0),
                (unsigned long long)(below?below->memory->bytes():0),(unsigned long long)(above?above->iova:0));
            /* The same test for the low 32 bits alone: if a stray high word is a tag and not part of
             * the address, the low half is the address the block actually meant. */
            if(last_fault_>>32) {
                const uint64_t lowform=last_fault_&UINT64_C(0xffffffff);
                const Mapping *in2=nullptr,*bel2=nullptr,*abo2=nullptr;
                for(size_t i=0;mappings_ && i<high_;++i) {
                    const Mapping &m=mappings_[i];
                    if(!m.memory)continue;
                    const uint64_t bytes=m.memory->bytes();
                    if(lowform>=m.iova && lowform<m.iova+bytes)in2=&m;
                    if(m.iova<=lowform && (!bel2 || m.iova>bel2->iova))bel2=&m;
                    if(m.iova>lowform && (!abo2 || m.iova<abo2->iova))abo2=&m;
                }
                IOLog("MARBLE VM LOW: addr=%#llx inside=%u below=%#llx+%llu above=%#llx asid=%u\n",
                    (unsigned long long)lowform,in2?1u:0u,(unsigned long long)(bel2?bel2->iova:0),
                    (unsigned long long)(bel2?bel2->memory->bytes():0),(unsigned long long)(abo2?abo2->iova:0),
                    (unsigned)(context_?context_->asid:0));
            }
        }
        const IOReturn recovered=native_adreno_recover_now();
        IOLog("MARBLE VM FAULT RECOVER: vm=%p recovered=%#x\n",(void *)this,(unsigned)recovered);
        if(!recovered) {result_={};return kIOReturnBusy;}
    }
    /* Which SMMU status ended this address space: the first one decides every later unmap, so
     * the boot page has to name it (stage is the caller's trace_stage). */
    IOLog("MARBLE VM POISON: vm=%p status=%#x stage=%u high=%zu hangs=%u restarts=%u failed=%u\n",(void *)this,(unsigned)status,
        (unsigned)native_adreno_trace_stage,(size_t)high_,(unsigned)native_adreno_recovery[0],
        (unsigned)native_adreno_recovery[1],(unsigned)native_adreno_recovery[2]);
    /* The live mappings' windows: a fault address inside one of them is a page-level hole, one
     * outside every one of them is an address the stream invented (or a 32-bit truncation). */
    {
        unsigned shown=0,hit=0;
        for(size_t i=0;mappings_ && i<high_;++i) {
            const Mapping &m=mappings_[i];
            if(!m.memory)continue;
            const uint64_t bytes=m.memory->bytes();
            const bool contains=last_fault_>=m.iova && last_fault_<m.iova+bytes;
            /* A fault address below the client window can be the low half of a mapping above it
             * (a 32-bit field in a command stream): flag the mapping whose low 32 bits match. */
            const bool truncates=!contains && last_fault_ &&
                ((m.iova^(last_fault_))&UINT64_C(0xffffffff))<UINT64_C(0x1000000) &&
                (m.iova>>32)!=(last_fault_>>32);
            if(contains)++hit;
            if(shown<24 || contains || truncates)
                IOLog("MARBLE VM MAP: iova=%#llx bytes=%llu handle=%llu spans=%zu wb=%u%s\n",
                    (unsigned long long)m.iova,(unsigned long long)bytes,(unsigned long long)m.handle,
                    m.spans,(unsigned)m.writeback,contains?" <-- FAULT":(truncates?" <-- TRUNCATED?":""));
            ++shown;
        }
        IOLog("MARBLE VM FAULT: far=%#llx mappings=%u containing=%u\n",
            (unsigned long long)last_fault_,shown,hit);
        /* The fault address below every mapping of a client whose window starts at 4 GiB is either a real
         * address this VM never mapped or the low half of one it did: test each 32-bit re-attachment
         * against the live mappings, and name the nearest mapping below it. */
        for(unsigned k=0;k<4 && last_fault_;++k) {
            const uint64_t cand=last_fault_+((uint64_t)k<<32);
            const Mapping *inside=nullptr,*below=nullptr;
            for(size_t i=0;mappings_ && i<high_;++i) {
                const Mapping &m=mappings_[i];
                if(!m.memory)continue;
                const uint64_t bytes=m.memory->bytes();
                if(cand>=m.iova && cand<m.iova+bytes)inside=&m;
                if(m.iova<=cand && (!below || m.iova>below->iova))below=&m;
            }
            IOLog("MARBLE VM FAULT CAND: +%uG=%#llx inside=%u below=%#llx belowbytes=%llu\n",k,
                (unsigned long long)cand,inside?1u:0u,
                (unsigned long long)(below?below->iova:0),(unsigned long long)(below?below->memory->bytes():0));
        }
    }
    poisoned_=true;result_.operation=status;result_.complete=false;
    for(size_t i=0;mappings_ && i<high_;++i)if(mappings_[i].memory)mappings_[i].memory->quarantine();
    for(auto &r:regions_)if(r.arena) {r.tables->quarantine();r.state->poisoned=1;}
    if(fault_streams_) {
        ArmSmmu4KStreamResult routes;
        result_.quarantine=ArmSmmu4KFaultStreams(&io_,streams_,&routes);
    }
    return kIOReturnIOError;
}
IOReturn NativeAdrenoVm::attach(const ArmSmmu4KIo *io,ArmSmmu4KContextConfig *context,
    ArmSmmu4KStreamState *streams,const NativeAdrenoVmRegion *lower,const NativeAdrenoVmRegion *upper,
    size_t capacity,unsigned budget)
{
    if(attached_ || changes_ || poisoned_)return kIOReturnBusy;
    if(!io || !context || !streams || (!lower && !upper) || !capacity ||
        !budget || budget>1048576 || (lower && !validBinding(*lower,0)) || (upper && !validBinding(*upper,1)))
        return kIOReturnBadArgument;
    const size_t first=capacity<1024?capacity:1024;
    changes_=IONewData(ArmSmmu4KRange,first);alias_scratch_=IONewData(uint32_t,first);mappings_=IONewData(Mapping,64);
    order_=IONewData(uint32_t,64);
    capacity_=first;mapping_capacity_=64;
    if(!changes_ || !alias_scratch_ || !mappings_ || !order_ || !index_.allocate()) {freeTables();return kIOReturnNoMemory;}
    memset(mappings_,0,sizeof(Mapping)*64);
    free_hint_=0;high_=0;memset(class_spans_,0,sizeof(class_spans_));order_count_[0]=order_count_[1]=0;
    io_=*io;context_=context;streams_=streams;budget_=budget;
    if(lower)regions_[0]=*lower;if(upper)regions_[1]=*upper;
    for(unsigned i=0;i<2;++i)if(regions_[i].arena) {
        if(NativeAdrenoBindSmmuVisibility(regions_[i].tables,&visibility_[i])!=kIOReturnSuccess) {
            freeTables();regions_[0]={};regions_[1]={};return kIOReturnBadArgument;
        }
        regions_[i].arena->alias_scratch=alias_scratch_;regions_[i].arena->alias_scratch_entries=capacity_;
    }
    attached_=true;
    ArmSmmu4KStatus status=observe();if(status)return fail(status);
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::abandon()
{
    IOLog("MARBLE VM ABANDON ENTER: vm=%p attached=%u poisoned=%u high=%zu\n",(void *)this,
        attached_?1u:0u,poisoned_?1u:0u,(size_t)high_);
    if(!attached_ && !poisoned_)return kIOReturnNotReady;
    /* The bank stops using this table before its pages go: SCTLR=0, then the fault it raised cleared
     * (CB_FSR is write-one-to-clear) so the next attach starts from a bank with no stale fault. */
    if(io_.write32 && io_.barrier && regions_[0].state) {
        const size_t cb=(size_t)regions_[0].state->context_offset;
        uint32_t fsr=0;
        (void)io_.write32(io_.cookie,cb,0u);
        /* And TTBR0 with it: the bank must not keep pointing at a table whose pages go back below. */
        if(io_.write64) (void)io_.write64(io_.cookie,cb+0x20,0ull);
        if(!io_.read32(io_.cookie,cb+0x58,&fsr) && fsr) (void)io_.write32(io_.cookie,cb+0x58,fsr);
        (void)io_.barrier(io_.cookie);
        IOLog("MARBLE VM ABANDON: vm=%p cb=%#zx fsr=%#x high=%zu\n",(void *)this,cb,(unsigned)fsr,(size_t)high_);
    }
    for(size_t i=0;mappings_ && i<high_;++i)if(mappings_[i].memory)mappings_[i].memory->abandon();
    for(auto &r:regions_)if(r.arena && r.tables)(void)r.tables->abandon();
    freeTables();
    attached_=false;poisoned_=false;regions_[0]={};regions_[1]={};context_=nullptr;streams_=nullptr;
    capacity_=mapping_capacity_=0;
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::detach()
{
    if(poisoned_ || objects_ || spanCount())return kIOReturnBusy;
    if(!attached_)return kIOReturnNotReady;
    for(auto &r:regions_)if(r.arena) {r.arena->alias_scratch=nullptr;r.arena->alias_scratch_entries=0;}
    freeTables();
    attached_=false;regions_[0]={};regions_[1]={};context_=nullptr;streams_=nullptr;capacity_=mapping_capacity_=0;
    return kIOReturnSuccess;
}
void NativeAdrenoVm::freeTables()
{
    if(changes_)IODeleteData(changes_,ArmSmmu4KRange,capacity_);
    if(alias_scratch_)IODeleteData(alias_scratch_,uint32_t,capacity_);
    if(mappings_)IODeleteData(mappings_,Mapping,mapping_capacity_);
    if(order_)IODeleteData(order_,uint32_t,mapping_capacity_);
    index_.release();
    changes_=nullptr;alias_scratch_=nullptr;mappings_=nullptr;order_=nullptr;capacity_=mapping_capacity_=0;
}
bool NativeAdrenoVm::growScratch(size_t needed)
{
    if(needed<=capacity_)return true;
    if(needed>UINT32_MAX || needed>SIZE_MAX/2/sizeof(ArmSmmu4KRange))return false;
    size_t size=capacity_*2;if(size<needed)size=needed;
    ArmSmmu4KRange *made=IONewData(ArmSmmu4KRange,size);
    if(!made)return false;
    uint32_t *scratch=IONewData(uint32_t,size);
    if(!scratch) {IODeleteData(made,ArmSmmu4KRange,size);return false;}
    IODeleteData(changes_,ArmSmmu4KRange,capacity_);IODeleteData(alias_scratch_,uint32_t,capacity_);
    changes_=made;alias_scratch_=scratch;capacity_=size;
    for(auto &r:regions_)if(r.arena) {r.arena->alias_scratch=alias_scratch_;r.arena->alias_scratch_entries=capacity_;}
    return true;
}
bool NativeAdrenoVm::growMappings()
{
    if(mapping_capacity_>SIZE_MAX/2/sizeof(Mapping))return false;
    const size_t size=mapping_capacity_*2;
    Mapping *made=IONewData(Mapping,size);
    if(!made)return false;
    uint32_t *order=IONewData(uint32_t,size);
    if(!order) {IODeleteData(made,Mapping,size);return false;}
    memset(made,0,sizeof(Mapping)*size);
    memcpy(made,mappings_,sizeof(Mapping)*mapping_capacity_);
    memcpy(order,order_,sizeof(uint32_t)*(order_count_[0]+order_count_[1]));
    IODeleteData(mappings_,Mapping,mapping_capacity_);IODeleteData(order_,uint32_t,mapping_capacity_);
    mappings_=made;order_=order;mapping_capacity_=size;
    return true;
}
IOReturn NativeAdrenoVm::invalidateAsid()
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    uint64_t offset=0;
    for(const auto &region:regions_)if(region.state && region.state->context_offset)offset=region.state->context_offset;
    if(!offset)return kIOReturnNotReady;
    ArmSmmu4KProgramResult r;
    const ArmSmmu4KStatus status=ArmSmmu4KSyncContextTlb(&io_,offset,context_->asid,0,budget_,&r);
    return status?fail(status):kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::findAddress(unsigned upper,size_t bytes,uint64_t alignment,uint64_t *out) const
{
    if(!out)return kIOReturnBadArgument;*out=0;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(upper>1 || !regions_[upper].arena || !bytes || (bytes&4095) || alignment<4096 ||
        (alignment&(alignment-1)))return kIOReturnBadArgument;
    const ArmSmmu4KLiveArena *a=regions_[upper].arena;
    uint64_t offset=0;
    for(size_t i=orderBegin(upper);;++i) {
        uint64_t rem=(a->iova+offset)&(alignment-1),padding=rem?alignment-rem:0;
        if(padding>a->bytes-offset)return kIOReturnNoResources;offset+=padding;
        if(bytes>a->bytes-offset)return kIOReturnNoResources;
        const Mapping *m=i<orderEnd(upper)?&mappings_[order_[i]]:nullptr;
        if(!m || (m->iova-a->iova>=offset && bytes<=m->iova-a->iova-offset))
            {*out=a->iova+offset;return kIOReturnSuccess;}
        uint64_t end=m->iova-a->iova+m->memory->bytes();
        if(end>offset)offset=end;
    }
}
IOReturn NativeAdrenoVm::preflight(const NativeAdrenoMemory *memory,unsigned upper,uint64_t iova,
    unsigned permissions,unsigned writeback,unsigned shareability,bool exclusive) const
{
    if(!memory || upper>1 || !regions_[upper].arena || !memory->backed() || memory->quarantined() ||
        !memory->bytes() || !memory->spanCount() || !(permissions&ArmSmmu4KRead) || (permissions&~15u) ||
        writeback>1 || (shareability!=2 && shareability!=3))return kIOReturnBadArgument;
    const ArmSmmu4KLiveArena *a=regions_[upper].arena;
    if((iova&4095) || iova<a->iova || iova-a->iova>=a->bytes || memory->bytes()>a->bytes-(iova-a->iova))
        return kIOReturnBadArgument;
    {
        /* Mappings are sorted by address and disjoint: only the first one not wholly below iova can overlap (native addresses may end at
         * 2^64, so ends are compared as last bytes). */
        const size_t i=orderAt(upper,iova);
        if(i<orderEnd(upper) && mappings_[order_[i]].iova<=iova+(memory->bytes()-1))return kIOReturnBusy;
    }
    if(a->config.output_bits<32 || a->config.output_bits>48)return kIOReturnBadArgument;
    uint64_t offset=0,limit=UINT64_C(1)<<a->config.output_bits;
    for(size_t j=0;j<memory->spanCount();++j) {
        const auto &span=memory->spans()[j];
        if(span.offset!=offset || !span.physical || !span.bytes || ((span.physical|span.bytes)&4095) ||
            span.bytes>memory->bytes()-offset || span.physical>=limit || span.bytes>limit-span.physical)
            return kIOReturnBadArgument;
        for(const auto &r:regions_)if(r.arena && r.tables->overlaps(span.physical,span.bytes))return kIOReturnBadArgument;
        offset+=span.bytes;
    }
    if(offset!=memory->bytes())return kIOReturnBadArgument;
    /* exclusive (exclusivePages): no mapped range can alias these pages in conflict, so the pass over every other class's ranges is
     * not needed. i568: this pass and the table transaction's walked every one of about 50000 ranges on each map, 0.6 ms of its 0.66. */
    if(exclusive)return kIOReturnSuccess;
    /* Only another cache/shareability/privilege class can conflict. The new spans are indexed by physical address in the scratch (the
     * caller grew it to them) and every mapped span of another class is looked up in O(log n). Pages of this driver's own buffers are
     * all in its ownership map: an import none of whose pages is there can only alias another import. */
    const unsigned mine=aliasClass(permissions,writeback,shareability);
    if(spanCount()==class_spans_[mine&15])return kIOReturnSuccess;
    if(!alias_scratch_ || memory->spanCount()>capacity_)return kIOReturnNoResources;
    const bool importsOnly=memory->imported() && !NativeAdrenoMemory::ownsAnyPage(memory->spans(),memory->spanCount());
    for(size_t i=0;i<memory->spanCount();++i)alias_scratch_[i]=(uint32_t)i;
    NativeAdrenoPhysicalIndex<NativeAdrenoPhysicalSpan> index(memory->spans(),alias_scratch_,memory->spanCount());
    for(size_t k=0;k<high_;++k) {
        const Mapping &m=mappings_[k];
        if(!m.memory || !m.mapped_spans || aliasClass(m.permissions,m.writeback,m.shareability)==mine)continue;
        if(importsOnly && !m.memory->imported())continue;
        for(size_t j=0;j<m.memory->spanCount();++j)
            if(index.overlaps(m.memory->spans()[j].physical,m.memory->spans()[j].bytes))return kIOReturnBadArgument;
    }
    return kIOReturnSuccess;
}
/* Whether no mapped range can alias memory's pages with another cache/shareability/privilege class. A buffer this driver allocated
 * owns its pages until its unmap has completed (the free waits for it). An import (a user range, usually an IOSurface, which any
 * process may import again) can alias only another import or a range of driver memory it covers: it is exclusive when every mapped
 * import has its class and none of its pages lies in a buffer of this driver (NativeAdrenoMemory::ownsAnyPage). i568: about 100
 * surface imports of 5000-6000 spans each, every one checked against every other range. */
bool NativeAdrenoVm::exclusivePages(const NativeAdrenoMemory *memory,unsigned cls) const
{
    if(!memory || !memory->imported())return true;   /* preflight refuses a null one */
    size_t imports=0;for(size_t k=0;k<16;++k)imports+=import_spans_[k];
    if(imports!=import_spans_[cls&15])return false;
    return !NativeAdrenoMemory::ownsAnyPage(memory->spans(),memory->spanCount());
}
NativeAdrenoVm::Mapping *NativeAdrenoVm::find(uint64_t handle)
{return const_cast<Mapping *>(static_cast<const NativeAdrenoVm *>(this)->find(handle));}
const NativeAdrenoVm::Mapping *NativeAdrenoVm::find(uint64_t handle) const
{
    const uint32_t slot=mappings_?index_.find(handle):UINT32_MAX;
    if(slot>=mapping_capacity_)return nullptr;
    const Mapping *m=&mappings_[slot];
    return m->handle==handle && m->memory?m:nullptr;
}
size_t NativeAdrenoVm::orderAt(unsigned upper,uint64_t iova) const
{
    size_t low=orderBegin(upper),high=orderEnd(upper);
    while(low<high) {
        const size_t mid=low+(high-low)/2;
        const Mapping &m=mappings_[order_[mid]];
        if(m.iova+(m.memory->bytes()-1)<iova)low=mid+1;else high=mid;
    }
    return low;
}
/* A mapping whose spans the table now holds takes its place in its region's order; its spans count for their region and class. */
void NativeAdrenoVm::insert(Mapping *record)
{
    const size_t at=orderAt(record->upper,record->iova),total=order_count_[0]+order_count_[1];
    memmove(order_+at+1,order_+at,(total-at)*sizeof(*order_));
    order_[at]=(uint32_t)(record-mappings_);++order_count_[record->upper];
    class_spans_[aliasClass(record->permissions,record->writeback,record->shareability)&15]+=record->spans;
    if(record->upper)upper_count_+=record->spans;else lower_count_+=record->spans;
}
bool NativeAdrenoVm::erase(Mapping *record)
{
    const size_t at=orderAt(record->upper,record->iova),total=order_count_[0]+order_count_[1];
    if(at>=orderEnd(record->upper) || order_[at]!=(uint32_t)(record-mappings_))return false;
    memmove(order_+at,order_+at+1,(total-at-1)*sizeof(*order_));
    --order_count_[record->upper];
    class_spans_[aliasClass(record->permissions,record->writeback,record->shareability)&15]-=record->spans;
    if(record->upper)upper_count_-=record->spans;else lower_count_-=record->spans;
    return true;
}
IOReturn NativeAdrenoVm::map(NativeAdrenoMemory *memory,unsigned upper,uint64_t iova,
    unsigned permissions,unsigned writeback,unsigned shareability,uint64_t *handle)
{
    if(!handle)return kIOReturnBadArgument;*handle=0;result_={};
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    /* A mapping whose low 32 bits match the address this board faults at is the BO a truncated
     * command would have named; its life is the window that fault can come from. */
    if(memory && (uint32_t)iova==UINT32_C(0xc002c000))
        IOLog("MARBLE MAP MATCH: vm=%p iova=%#llx bytes=%llu\n",(void *)this,
            (unsigned long long)iova,(unsigned long long)memory->bytes());
    if(memory && memory->bytes()) {
        NativeAdrenoRecordRange(this,iova,memory->bytes(),1);
        NativeAdrenoGlobalMapAdd(asid(),iova,memory->bytes());
    }
    PhaseClock clock;
    const unsigned cls=aliasClass(permissions,writeback,shareability)&15;
    /* Room for the new spans' table transaction and their alias index. */
    if(memory && memory->spanCount() && !growScratch(memory->spanCount()))return kIOReturnNoResources;
    const bool exclusive=exclusivePages(memory,cls);
    IOReturn checked=preflight(memory,upper,iova,permissions,writeback,shareability,exclusive);if(checked)return checked;
    if(next_handle_==UINT64_MAX)return kIOReturnNoResources;
    clock.lap(0,5); /* Previously omitted preflight; map slot 5 was unused. */
    ArmSmmu4KStatus status=observeCheap();if(status)return fail(status);
    clock.lap(0,1);
    if(!index_.reserve(objects_+1))return kIOReturnNoMemory;   /* the handle's index cell is had before anything changes */
    checked=memory->holdForDevice();if(checked)return checked;
    Mapping *record=nullptr;
    for(;;) {
        for(size_t i=free_hint_;i<mapping_capacity_;++i)if(!mappings_[i].memory) {
            record=&mappings_[i];free_hint_=i+1;if(high_<i+1)high_=i+1;break;
        }
        if(record || !growMappings())break;
    }
    if(!record) {memory->quarantine();return fail(ArmSmmu4KStateMismatch);}
    *record={memory,0,iova,memory->spanCount(),0,permissions,writeback,shareability,0,upper};++objects_;
    if(coherentMapping(writeback))native_adreno_coherent_skips[0]=native_adreno_coherent_skips[0]+1;
    else {
        checked=memory->publishForDevice(0,memory->bytes(),permissions&ArmSmmu4KWrite,distrust_write_combined_);
        if(checked)return fail(ArmSmmu4KIoError);
    }
    clock.lap(0,2);
    /* Every span in one table transaction (the scratch was grown to them). */
    const size_t spans=record->spans;
    ArmSmmu4KRange *changes=changes_;
    for(size_t i=0;i<spans;++i) {
        const auto &span=memory->spans()[i];
        changes[i]={iova+span.offset,span.physical,span.bytes,permissions,writeback,shareability};
    }
    /* preflight cleared the pages of conflicting aliases with every range of both regions (exclusive, or checked against the other
     * classes' ranges there), so the table transaction does not check them against the existing ranges a second time: that pass
     * sorted every other-class range on each import map (i35abaf83: imports not exclusive 1679 maps, 3.56 ms each, 79% of all map
     * time). */
    ArmSmmu4KLiveRegion lower=region(0),high=region(1);ArmSmmu4KLiveResult update;
    status=ArmSmmu4KLiveMapContextBatchExclusive(&io_,streams_->bank,context_,lower.arena?&lower:nullptr,
        high.arena?&high:nullptr,upper,&visibility_[upper],changes,spans,budget_,&update);
    if(status==ArmSmmu4KCapacity) {
        /* No table page could be had: the kit linked only empty tables and wrote no leaf, so the map is undone and the VM stays usable,
         * as a failed io-pgtable map returns -ENOMEM. */
        const size_t slot=size_t(record-mappings_);*record={};--objects_;if(slot<free_hint_)free_hint_=slot;
        if(memory->retireAfterQuiescence()!=kIOReturnSuccess)return fail(ArmSmmu4KStateMismatch);
        result_.operation=status;
        return kIOReturnNoMemory;
    }
    if(status)return fail(status);
    clock.lap(0,3);
    insert(record);record->mapped_spans=spans;result_.completed_spans=spans;
    if(memory->imported())import_spans_[cls]+=spans;
    clock.lap(0,4);clock.done(0,memory->bytes());
    {
        const unsigned kind=!memory->imported()?0:exclusive?1:2;
        native_adreno_vm_kind_us[kind][0]=native_adreno_vm_kind_us[kind][0]+1;
        native_adreno_vm_kind_us[kind][1]=native_adreno_vm_kind_us[kind][1]+clock.elapsed();
        native_adreno_vm_kind_us[kind][2]=native_adreno_vm_kind_us[kind][2]+spans;
    }
    record->handle=next_handle_++;*handle=record->handle;index_.insert(record->handle,(uint32_t)(record-mappings_));
    result_.complete=true;return kIOReturnSuccess;
}
void NativeAdrenoVm::faultNeighborhood(uint64_t far) const
{
    /* Across every address space, not just this one: the VM that observes a shared bank's fault is
     * not always the VM that owns the stream (own_live=0 in boot368 while 211 mappings were live).
     * A nearest mapping below the address names the buffer it ran off the end of. */
    const uint64_t forms[2]={far,far&UINT64_C(0xffffffff)};
    unsigned live=0,owned=0;
    const NativeAdrenoGlobalMap *below=nullptr,*above=nullptr;
    for(uint32_t i=0;i<1024;++i) {
        const NativeAdrenoGlobalMap &m=g_gmap[i];
        if(!m.live) continue;
        ++live;
        for(unsigned f=0;f<2;++f) {
            if(forms[f]>=m.iova && forms[f]<m.iova+m.bytes) {
                IOLog("MARBLE NEAR HIT: asid=%u form=%u iova=%#llx bytes=%llu off=%llu owner_asid=%u\n",
                    asid(),f,(unsigned long long)m.iova,(unsigned long long)m.bytes,
                    (unsigned long long)(forms[f]-m.iova),m.asid);
            }
        }
        if(m.asid==asid()) ++owned;
        if(m.iova<=far && (!below || m.iova>below->iova)) below=&m;
        if(m.iova>far && (!above || m.iova<above->iova)) above=&m;
    }
    if(below) IOLog("MARBLE NEAR BELOW: near_asid=%u iova=%#llx bytes=%llu end=%#llx delta=%#llx\n",
        below->asid,(unsigned long long)below->iova,(unsigned long long)below->bytes,
        (unsigned long long)(below->iova+below->bytes),
        (unsigned long long)(far-(below->iova+below->bytes)));
    if(above) IOLog("MARBLE NEAR ABOVE: near_asid=%u iova=%#llx bytes=%llu gap=%#llx\n",
        above->asid,(unsigned long long)above->iova,(unsigned long long)above->bytes,
        (unsigned long long)(above->iova-far));
    {
        /* Where the address space as a whole ends: an address just past the highest allocation is a
         * different bug from one in the middle of the window. */
        const NativeAdrenoGlobalMap *top=nullptr;
        for(uint32_t i=0;i<1024;++i) {
            const NativeAdrenoGlobalMap &m=g_gmap[i];
            if(!m.live) continue;
            if(!top || m.iova+m.bytes>top->iova+top->bytes) top=&m;
        }
        if(top) IOLog("MARBLE NEAR TOP: asid=%u iova=%#llx bytes=%llu end=%#llx\n",top->asid,
            (unsigned long long)top->iova,(unsigned long long)top->bytes,
            (unsigned long long)(top->iova+top->bytes));
    }
    IOLog("MARBLE NEAR DONE: far=%#llx global_live=%u own_asid=%u own_live=%u\n",
        (unsigned long long)far,live,asid(),owned);
}

IOReturn NativeAdrenoVm::unmap(uint64_t handle)
{
    native_adreno_trace_stage=10;
    result_={};if(!attached_ || poisoned_)return kIOReturnNotReady;
    Mapping *record=find(handle);if(!record)return kIOReturnBadArgument;
    if((uint32_t)record->iova==UINT32_C(0xc002c000))
        IOLog("MARBLE UNMAP MATCH: vm=%p iova=%#llx bytes=%llu jobs=%u\n",(void *)this,
            (unsigned long long)record->iova,(unsigned long long)record->memory->bytes(),(unsigned)record->jobs);
    if(record->jobs)return kIOReturnBusy;
    NativeAdrenoRecordRange(this,record->iova,record->memory?record->memory->bytes():0,2);
    NativeAdrenoGlobalMapRemove(record->iova);
    PhaseClock clock;
    ArmSmmu4KStatus status=observeCheap();
    native_adreno_trace_stage=11;
    if(status)return fail(status);
    clock.lap(1,1);
    const unsigned upper=record->upper;
    if(coherentMapping(record->writeback))native_adreno_coherent_skips[1]=native_adreno_coherent_skips[1]+1;
    else if(record->permissions&ArmSmmu4KWrite) {
        if(record->memory->acquireDeviceWrites(0,record->memory->bytes())!=kIOReturnSuccess)
            return fail(ArmSmmu4KIoError);
    }
    clock.lap(1,2);
    /* The mapping's spans, as it mapped them, in one transaction; they are also the existing ranges the kit checks each leaf against
     * (the descriptor it must hold before it is cleared, which the kit then reads from the table). */
    const size_t spans=record->spans;
    if(spans!=record->mapped_spans || spans>capacity_ || record->memory->spanCount()!=spans)return fail(ArmSmmu4KStateMismatch);
    for(size_t i=0;i<spans;++i) {
        const auto &span=record->memory->spans()[i];
        changes_[i]={record->iova+span.offset,span.physical,span.bytes,record->permissions,record->writeback,record->shareability};
    }
    ArmSmmu4KLiveRegion lower=upper?region(0):region(0,changes_,spans),high=upper?region(1,changes_,spans):region(1);
    ArmSmmu4KLiveResult update;
    native_adreno_trace_stage=12;
    status=ArmSmmu4KLiveUpdateContextBatch(&io_,streams_->bank,context_,lower.arena?&lower:nullptr,
        high.arena?&high:nullptr,upper,&visibility_[upper],changes_,spans,0,budget_,&update);
    native_adreno_trace_stage=13;
    if(status)return fail(status);
    clock.lap(1,3);
    if(!erase(record))return fail(ArmSmmu4KStateMismatch);
    record->mapped_spans=0;result_.completed_spans=spans;
    native_adreno_trace_stage=14;
    clock.lap(1,4);
    if(record->memory->retireAfterQuiescence()!=kIOReturnSuccess)return fail(ArmSmmu4KStateMismatch);
    clock.lap(1,5);clock.done(1,record->memory->bytes());
    if(record->memory->imported())import_spans_[aliasClass(record->permissions,record->writeback,record->shareability)&15]-=spans;
    {
        const unsigned kind=record->memory->bytes()<=(size_t)ArmSmmu4KTlbPageLimit*4096?3:4;   /* page TLBIs, else the ASID */
        native_adreno_vm_kind_us[kind][0]=native_adreno_vm_kind_us[kind][0]+1;
        native_adreno_vm_kind_us[kind][1]=native_adreno_vm_kind_us[kind][1]+clock.elapsed();
        native_adreno_vm_kind_us[kind][2]=native_adreno_vm_kind_us[kind][2]+spans;
    }
    index_.erase(record->handle);
    const size_t slot=(size_t)(record-mappings_);if(slot<free_hint_)free_hint_=slot;
    *record={};--objects_;
    while(high_ && !mappings_[high_-1].memory)--high_;result_.complete=true;return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::describe(uint64_t handle,uint64_t *iova,size_t *bytes,
    unsigned *permissions) const
{
    if(!iova || !bytes || !permissions)return kIOReturnBadArgument;
    *iova=0;*bytes=0;*permissions=0;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    const Mapping *mapping=find(handle);if(!mapping)return kIOReturnBadArgument;
    *iova=mapping->iova;*bytes=mapping->memory->bytes();*permissions=mapping->permissions;
    return mapping->mapped_spans==mapping->spans?kIOReturnSuccess:kIOReturnNotReady;
}
/* TLBIALL of the bank before a submission. Where a table update has observed the bank's image (each region's whole-verification
 * update remembers its register offset), the invalidation alone: the image and faults were observed there and every 64th table
 * operation since (int-159: a submission spent 1.3 ms in the kernel, most of it reading SMMU registers). */
IOReturn NativeAdrenoVm::invalidateTlb()
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    ArmSmmu4KProgramResult r;
    uint64_t offset=0;
    for(const auto &region:regions_)if(region.state && region.state->context_offset)offset=region.state->context_offset;
    const ArmSmmu4KStatus status=offset?ArmSmmu4KSyncContextTlb(&io_,offset,context_->asid,1,budget_,&r):
        ArmSmmu4KInvalidateAllOwnedContext(&io_,streams_->bank,context_,budget_,&r);
    return status?fail(status):kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::publishMapped()
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory)continue;
        if(coherentMapping(m.writeback) || importedUntouched(m.memory)) {native_adreno_coherent_skips[2]=native_adreno_coherent_skips[2]+1;continue;}
        if(m.memory->publishForDevice(0,m.memory->bytes(),true,distrust_write_combined_,NativeAdrenoPhaseSubmit))return fail(ArmSmmu4KIoError);
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::acquireImported()
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory || !m.memory->imported() || !(m.permissions&ArmSmmu4KWrite))continue;
        if(coherentMapping(m.writeback) || importedUntouched(m.memory)) {native_adreno_coherent_skips[3]=native_adreno_coherent_skips[3]+1;continue;}
        if(m.memory->acquireDeviceWrites(0,m.memory->bytes(),NativeAdrenoPhaseComplete))return fail(ArmSmmu4KIoError);
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::sampleWord(uint64_t iova,uint32_t *cached,uint32_t *dram) const
{
    if(!cached || !dram)return kIOReturnBadArgument;
    *cached=*dram=~0u;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(iova&3)return kIOReturnBadArgument;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory || iova<m.iova || iova-m.iova>=m.memory->bytes())continue;
        const size_t offset=(size_t)(iova-m.iova);
        if(m.memory->mapping())*cached=static_cast<const volatile uint32_t *>(m.memory->mapping())[offset/4];
        for(size_t j=0;j<m.memory->spanCount();++j) {
            const auto &span=m.memory->spans()[j];
            if(offset<span.offset || offset-span.offset>=span.bytes)continue;
            uint32_t value=0;
            /* DRAM first: the cached reader writes its line back, so read after it DRAM would always agree (int-099). */
            if(native_adreno_dram_read32 && !native_adreno_dram_read32(span.physical+(offset-span.offset),&value))*dram=value;
            /* A write-combined BO's own mapping is non-cacheable: read the cacheable alias instead, so a dirty line is still seen. */
            if(native_adreno_cached_read32 && !native_adreno_cached_read32(span.physical+(offset-span.offset),&value))*cached=value;
            break;
        }
        return kIOReturnSuccess;
    }
    return kIOReturnBadArgument;
}
IOReturn NativeAdrenoVm::reassertWriteCombined(uint32_t *reset) const
{
    if(!reset)return kIOReturnBadArgument;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory)continue;
        const IOReturn status=m.memory->reassertWriteCombined(reset);
        if(status)return status;
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::auditRange(uint64_t iova,size_t bytes,uint32_t *lines,uint32_t *dirty,uint32_t *stale) const
{
    if(!lines || !dirty || !stale)return kIOReturnBadArgument;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(!native_adreno_line_audit)return kIOReturnUnsupported;
    if(!bytes || iova>UINT64_MAX-bytes)return kIOReturnBadArgument;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory || iova<m.iova || iova-m.iova>=m.memory->bytes())continue;
        if(!m.memory->writeCombined())return kIOReturnSuccess;   /* maintained before every submission anyway */
        /* Whole lines; the range is clipped to its BO. */
        size_t at=(size_t)(iova-m.iova)&~(size_t)63;
        const size_t end=(size_t)(iova-m.iova)+bytes>m.memory->bytes()?m.memory->bytes():(size_t)(iova-m.iova)+bytes;
        while(at<end) {
            const NativeAdrenoPhysicalSpan *span=nullptr;
            for(size_t j=0;j<m.memory->spanCount();++j) {
                const auto &s=m.memory->spans()[j];
                if(at>=s.offset && at-s.offset<s.bytes) {span=&s;break;}
            }
            if(!span)return kIOReturnBadArgument;
            const uint64_t physical=span->physical+(at-span->offset);
            size_t chunk=4096-(size_t)(physical&4095);
            if(chunk>span->offset+span->bytes-at)chunk=span->offset+span->bytes-at;
            if(chunk>end-at)chunk=(end-at+63)&~(size_t)63;
            if(native_adreno_line_audit(physical,chunk,dirty,stale))return kIOReturnIOError;
            *lines+=(uint32_t)(chunk/64);at+=chunk;
        }
        return kIOReturnSuccess;
    }
    return kIOReturnBadArgument;
}
/* The DRAM word at offset of memory, through the board's uncached reader: system memory has no kernel mapping. */
static bool dramWord(const NativeAdrenoMemory &memory,size_t offset,uint32_t *value)
{
    if(!native_adreno_dram_read32)return false;
    for(size_t j=0;j<memory.spanCount();++j) {
        const auto &span=memory.spans()[j];
        if(offset>=span.offset && offset-span.offset<span.bytes)return !native_adreno_dram_read32(span.physical+(offset-span.offset),value);
    }
    return false;
}
IOReturn NativeAdrenoVm::peekWords(uint64_t iova,uint32_t *out,size_t count) const
{
    if(!out || !attached_ || poisoned_)return kIOReturnBadArgument;
    /* A word read has to start on a word: the DRAM path below dereferences the offset directly, and
     * an unaligned one is a data abort in the kernel, not a bad return. */
    if(iova&3)return kIOReturnBadArgument;
    for(size_t k=0;k<count;++k)out[k]=0;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory || iova<m.iova || iova-m.iova>=m.memory->bytes())continue;
        const size_t offset=(size_t)(iova-m.iova);
        if(!m.memory->mapping()) {
            for(size_t k=0;k<count && offset+4*k+4<=m.memory->bytes();++k)
                if(!dramWord(*m.memory,offset+4*k,&out[k]))return kIOReturnUnsupported;
            return kIOReturnSuccess;
        }
        for(size_t k=0;k<count && offset+4*k+4<=m.memory->bytes();++k)out[k]=static_cast<const volatile uint32_t *>(m.memory->mapping())[offset/4+k];
        return kIOReturnSuccess;
    }
    return kIOReturnBadArgument;
}
IOReturn NativeAdrenoVm::peekWordsUncached(uint64_t iova,uint32_t *out,size_t count) const
{
    if(!out || !attached_ || poisoned_ || !count)return kIOReturnBadArgument;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(!m.memory || iova<m.iova || iova-m.iova>=m.memory->bytes())continue;
        if(!m.memory->mapping())return peekWords(iova,out,count);   /* read from DRAM already */
        const size_t offset=(size_t)(iova-m.iova),first=offset&~(size_t)4095;
        const size_t end=offset+4*count<m.memory->bytes()?offset+4*count:m.memory->bytes();
        const size_t bytes=((end+4095)&~(size_t)4095)-first;
        IOReturn status=NativeAdrenoMaintainOwnedPages(static_cast<unsigned char *>(m.memory->mapping())+first,bytes,NativeAdrenoCleanInvalidate);
        NativeAdrenoNotePhase(NativeAdrenoPhaseDiagnostic,bytes);
        if(status)return status;
        return peekWords(iova,out,count);
    }
    return kIOReturnBadArgument;
}
bool NativeAdrenoVm::leafPhysical(uint64_t target,uint64_t *physical) const
{
    if(!physical || !attached_)return false;
    for(const auto &region:regions_) {
        const NativeAdrenoTablePages *tables=region.tables;
        if(!tables)continue;
        for(size_t p=0;p<tables->pageCount();++p) {
            const volatile uint64_t *words=tables->pageMapping(p);
            for(size_t i=0;i<512;++i) {
                const uint64_t d=words[i];
                if((d&3)==3 && (d&UINT64_C(0x0000fffffffff000))==target) {*physical=tables->pagePhysical(p)+8*i;return true;}
            }
        }
    }
    return false;
}
uint64_t NativeAdrenoVm::handleAt(uint64_t iova) const
{
    if(!attached_ || !mappings_)return 0;
    for(size_t i=0;i<high_;++i) {
        const Mapping &m=mappings_[i];
        if(m.memory && iova>=m.iova && iova-m.iova<m.memory->bytes())return m.handle;
    }
    return 0;
}
IOReturn NativeAdrenoVm::faultState(uint32_t out[4]) const
{
    if(!out || !attached_ || poisoned_)return kIOReturnBadArgument;
    uint64_t offset=0;
    for(const auto &region:regions_)if(region.state && region.state->context_offset)offset=region.state->context_offset;
    if(!offset)return kIOReturnNotReady;
    static const uint32_t regs[4]={0x58,0x60,0x64,0x68};
    for(unsigned i=0;i<4;++i)if(io_.read32(io_.cookie,(size_t)offset+regs[i],&out[i]))return kIOReturnIOError;
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::holdJob(uint64_t handle)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    Mapping *record=find(handle);if(!record)return kIOReturnBadArgument;
    if(record->jobs==UINT32_MAX)return kIOReturnNoResources;
    IOReturn status=record->memory->holdForDevice();if(status)return status;
    ++record->jobs;return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::retireJobAfterCompletion(uint64_t handle)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    Mapping *record=find(handle);if(!record || !record->jobs)return kIOReturnBadArgument;
    IOReturn status=record->memory->retireAfterQuiescence();if(status)return status;
    --record->jobs;return kIOReturnSuccess;
}

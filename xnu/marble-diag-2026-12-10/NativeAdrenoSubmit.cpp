#define NATIVE_GPU_TRACE_OPTIONAL
#include "NativeGpuTrace.h"
/* SPDX-License-Identifier: MIT */
#include "NativeAdrenoSubmit.h"
#include "AdrenoPM4.h"
#include <IOKit/IOLib.h>

/* CP_INDIRECT_BUFFER is opcode 0x3f with a 3-word payload: 64-bit GPU address
 * and IB_SIZE in dwords (bits 0..19), exactly as the pinned adreno_pm4.xml
 * domain states and Linux msm_gem_submit.c converts the userspace byte size. */
enum : uint32_t {SubmitIndirectBuffer=0x3f,SubmitIbWords=3,
    SubmitMaxBuffers=(uint32_t)NativeAdrenoSubmitMaxBuffers,SubmitMaxIbBytes=0xfffffu*4u,
    SubmitAuditBytes=256u*1024u};   /* IB bytes the write-combine audit compares per submission */
extern "C" {volatile uint32_t native_adreno_coherence[8];}
/* IBs per submission: [0] submissions, [1] IBs, [2] the most in one, [3] submissions with more than 16 (one frame was several before). */
extern "C" {volatile uint32_t native_adreno_submit_ibs[4];}
/* The table the ring last installed (NativeAdrenoRing::table()), so a fault can be compared with the
 * table the GPU was actually told to run. */
extern "C" {volatile uint64_t native_adreno_installed_table;}
/* The submission (1-based count) at which the write-combine audit found a dirty IB line or failed; 0 = never. */
extern "C" {volatile uint32_t native_adreno_wc_distrusted;}
/* The write-combine audit before each submission while trusted: [0] submissions audited, [1] IB lines compared, [2] dirty lines,
 * [3] stale clean lines, [4] the last audit failure (any failure also ends the trust), [5] pages found back at the default attribute
 * and write-combined again. */
extern "C" {volatile uint32_t native_adreno_wc_audit[6];}
/* Fence waits: [0] calls, [1] timeouts, [2] the fence of the last timed-out wait, [3] the fence value the GPU had written then, [4] the newest fence handed out,
 * [5] the newest completed, [6] waits for a fence no job holds (observeFence path), [7] the last fence refused as never submitted. */
extern "C" {volatile uint32_t native_adreno_fence_wait[8];}
/* The CP's state once a fence stopped advancing (NativeAdrenoRing::stallState): [0] the fence, [1] the timed-out waits of it so far, then
 * the ring's words. Taken at the 10th and again at the 1000th timed-out wait of the fence that is the next to complete. native_adreno_stall_mem
 * holds, from the same moment, the SMMU context's FSR, FAR (lo, hi) and FSYNR0, then for the BR IB1, the BV IB1 and the BV IB2 17 words: the
 * dword index in the IB where the 16 words that follow start (the IB1s are found from the ring packet before each read pointer, so the index
 * counts from the IB's start; for the BV IB2 only the fetch address is known and the index is 0xffff0000 + words before it), then the words.
 * The last 4: the map handle that was next when the stalled job was submitted, then the handles of the mappings under the BR IB1, the BV IB1
 * and the BV IB2 (0: unmapped). A handle at or above the first was mapped after the submission: its memory was freed and reused under the GPU. */
extern "C" {volatile uint32_t native_adreno_stall[2+NativeAdrenoRingStallWords];volatile uint32_t native_adreno_stall_mem[4+3*17+4];}
/* 16 words of the IB at start, from 12 dwords before the dword the thread has reached (size minus what remains). */
static void peekIb(const NativeAdrenoVm *vm,uint64_t start,uint32_t size,uint32_t remaining,volatile uint32_t *slot)
{
    uint32_t words[16]={};
    const uint32_t reached=remaining<=size?size-remaining:0,first=reached>12?reached-12:0;
    if(vm->peekWordsUncached(start+4ull*first,words,16))for(unsigned i=0;i<16;++i)words[i]=0xdeadbeef;
    slot[0]=first;
    for(unsigned i=0;i<16;++i)slot[1+i]=words[i];
}
/* 16 words around a fetch address whose IB start is unknown: from 12 words before it, or nearer when that crosses into no buffer. */
static void peekFetch(const NativeAdrenoVm *vm,uint64_t fetch,volatile uint32_t *slot)
{
    uint32_t words[16]={},before=12;
    while(before && vm->peekWordsUncached(fetch-4*before,words,16))before-=4;
    if(!before && vm->peekWordsUncached(fetch,words,16))for(unsigned i=0;i<16;++i)words[i]=0xdeadbeef;
    slot[0]=0xffff0000u+before;
    for(unsigned i=0;i<16;++i)slot[1+i]=words[i];
}
static uint32_t stall_fence,stall_timeouts,stall_stage;   /* stage: 0 none yet, 1 write pointer given again, 2 translations dropped, 3 bus drained */
static uint64_t stall_began_us,stall_last_us;   /* the fence's first and latest timed-out wait */
/* How long fences stayed pending from their first timed-out wait to their last: [i] under 1 << i ms for i < 7, [7] 64 ms or more. */
extern "C" {volatile uint32_t native_adreno_fence_pending[8];}
/* What the stall handler tried: [0] attempts, [1] the fence of the last attempt, [2] attempts after which that fence completed, [3] the
 * timed-out waits that fence had seen when it did. */
/* [4] bus drains, [5] client halt acknowledge, [6] arbiter halt acknowledge, [7] the fence of the last drain, [8] drains after which that fence completed */
extern "C" {volatile uint32_t native_adreno_unstick[15];}
/* The IBs of the last submissions: [slot] fence, iova low/high, bytes, then the first 28 dwords of the first IB (read as the kernel maps it). */
extern "C" {volatile uint32_t native_adreno_ib_log[4][4+28];volatile uint32_t native_adreno_ib_log_count;}
extern "C" volatile uint32_t native_adreno_table_switches[8];
/* Where the last recover() stopped: [0] the step (1 fence read, 2 restart hook, 3 table write, 4 nop encode, 5 replay vm, 6 replay submit), [1] the IOReturn or value there, [2] fence, [3] last submitted. */
extern "C" {volatile uint32_t native_adreno_recover_trace[4];}
/* The jobs' timeline (the newest native_adreno_tl_cap retired, allocated at attach): [0] fence | indirect buffers << 32 | ring status << 58, [1] submit
 * time (us), [2] the CP's always-on counter before the job's buffers, [3] after them (19.2 MHz ticks; 0 when not stamped), [4] GPU level at submit |
 * the submitting pid << 32, [5] when the driver saw the job retired (us, the submission clock), [6] ring | (priority + 1) << 4 | GPU role << 8 |
 * ring the CP ran at submit << 16 | switch in flight << 20 | restarts that replayed it << 24, [7] when it was last replayed (us, 0 never).
 * native_adreno_tl_count is the total. */
/* sheng-diag=1, set by the service before any client attaches: the driver's diagnostics (the jobs' timeline, the CP stamps) run only then. */
extern "C" {volatile uint32_t native_adreno_diag;}
extern "C" {volatile uint64_t (*native_adreno_tl)[8]=nullptr;volatile uint32_t native_adreno_tl_cap=0;volatile uint32_t native_adreno_tl_count;}
/* The stall handler's actions (the newest 32): [0] time (us), [1] fence, [2] event (1 write pointer given again and translations dropped, 3 bus drain,
 * 4 snapshot, 0 the stall ended) | timed-out waits << 8, [3] time the fence had been pending (us), [4] read and write pointer before | after << 32 for
 * events 1 and 3, [5] client queue, [6] the job's first buffer handle | its buffer count << 48, [7] the sequence number. */
extern "C" {volatile uint64_t native_adreno_stall_log[32][8];volatile uint32_t native_adreno_stall_log_count;}
extern "C" volatile uint32_t native_gpu_dcvs[15] __attribute__((weak_import));
IOReturn NativeAdrenoSubmit::poison()
{
    poisoned_=true;return kIOReturnIOError;
}
NativeAdrenoSubmit::Job *NativeAdrenoSubmit::find(uint32_t fence)
{
    if(fence)for(auto &job:jobs_)if(job.active && job.fence==fence)return &job;
    return nullptr;
}
NativeAdrenoSubmit::Job *NativeAdrenoSubmit::free()
{
    for(auto &job:jobs_)if(!job.active)return &job;
    Job **items=IONewData(Job *,jobs_.count+1);
    Job *job=items?new Job:nullptr;
    if(!job) {if(items)IODeleteData(items,Job *,jobs_.count+1);return nullptr;}
    for(size_t i=0;i<jobs_.count;++i)items[i]=jobs_.items[i];
    items[jobs_.count]=job;
    if(jobs_.items)IODeleteData(jobs_.items,Job *,jobs_.count);
    jobs_.items=items;++jobs_.count;
    return job;
}
IOReturn NativeAdrenoSubmit::attach(NativeAdrenoVm *vm,NativeAdrenoRing *ring)
{
    if(attached_ || poisoned_ || vm_ || ring_)return kIOReturnBusy;
    if(!vm || !ring || vm->poisoned() || ring->poisoned())return kIOReturnBadArgument;
    vm_=vm;ring_=ring;rings_[0]=ring;ring_count_=1;attached_=true;stats_={};table_vm_=vm;
    if(!native_adreno_tl && native_adreno_diag) {   /* the jobs' timeline is a diagnostic (sheng-diag=1) */
        const uint32_t cap=16384;
        volatile uint64_t (*memory)[8]=(volatile uint64_t (*)[8])IOMallocZero(sizeof(uint64_t)*8*cap);
        if(memory) {native_adreno_tl=memory;native_adreno_tl_cap=cap;}
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::setTableSwitching(unsigned mode,IOReturn (*write)(void *,uint64_t),void *cookie)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(mode>2 || (mode && !write) || outstanding())return kIOReturnBadArgument;
    table_mode_=mode;write_table_=write;table_cookie_=cookie;table_vm_=vm_;
    for(unsigned i=0;i<ring_count_;++i) {
        if(mode==2)ring(i)->tableInstalled(vm_->ttbr0());
        if(preemption() && ring(i)->resetExecutedTable(vm_->ttbr0()))return poison();
    }
    return kIOReturnSuccess;
}
/* Makes vm the table the GPU runs for the next submission. Mode 1: once every earlier job has finished, the CPU writes TTBR0 (the bank
 * caches translations per ASID, so the switch needs no TLB operation). Mode 2: the ring's next prologue carries the switch, which the CP
 * runs after every earlier submission. */
IOReturn NativeAdrenoSubmit::useVm(NativeAdrenoVm *vm,const NativeAdrenoRingClock *clock,unsigned index)
{
    if(!table_mode_)return kIOReturnSuccess;
    if(table_mode_==2) {ring(index)->useTable(vm->ttbr0());table_vm_=vm;return kIOReturnSuccess;}
    if(vm==table_vm_)return kIOReturnSuccess;
    if(!clock)return kIOReturnBadArgument;
    IOReturn status=waitAll(clock,2000000);
    if(status)return status;
    status=write_table_(table_cookie_,vm->ttbr0());
    if(status)return poison();
    native_adreno_table_switches[1]=native_adreno_table_switches[1]+1;
    table_vm_=vm;return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::forgetVm(NativeAdrenoVm *vm,const NativeAdrenoRingClock *clock,uint32_t timeout_us)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(!vm || vm==vm_)return kIOReturnBadArgument;
    IOReturn status=waitAll(clock,timeout_us);
    if(status)return status;
    bool used=table_vm_==vm;
    for(unsigned i=0;i<ring_count_;++i)used=used || ring(i)->table()==vm->ttbr0();
    if(!used)return kIOReturnSuccess;
    /* The GPU is idle and every queued switch has run: the CPU puts the default table back. */
    status=write_table_?write_table_(table_cookie_,vm_->ttbr0()):kIOReturnNotReady;
    if(status)return poison();
    native_adreno_table_switches[1]=native_adreno_table_switches[1]+1;
    for(unsigned i=0;i<ring_count_;++i) {
        if(table_mode_==2)ring(i)->tableInstalled(vm_->ttbr0());
        if(preemption() && ring(i)->resetExecutedTable(vm_->ttbr0()))return poison();
    }
    table_vm_=vm_;return kIOReturnSuccess;
}
/* The two rings share one fence numbering: the fence's low bits name its ring in a table the switch fills as each ring issues
 * (FenceMap entries; a fence is 32 bits, so the table is indexed by its low bits and checked against the fence it holds). Fences of
 * the first ring alone (no preemption) go to it without a lookup. */
void NativeAdrenoSubmit::noteFence(uint32_t fence,uint8_t index)
{
    const uint32_t slot=fence&(FenceMap-1);
    fence_tag_[slot]=fence;fence_ring_[slot]=index;
}
NativeAdrenoRing *NativeAdrenoSubmit::ringOfFence(uint32_t fence) const
{
    if(!preemption())return rings_[0];
    for(const auto &job:jobs_)if(job.active && job.fence==fence)return rings_[job.ring];
    if(!fence_tag_)return nullptr;
    const uint32_t slot=fence&(FenceMap-1);
    if(fence_tag_[slot]==fence) {
        const uint8_t index=fence_ring_[slot];
        return index<ring_count_?rings_[index]:rings_[0];
    }
    /* Older than the table: the fence still names its ring by which ring issued it last (each ring's numbers rise). */
    if((int32_t)(fence-rings_[0]->lastSubmitted())<=0)return rings_[0];
    return ring_count_>1?rings_[1]:rings_[0];
}
/* The ring a submission of this priority goes to: high (0), normal-high (4) and real-time (5) to the first, the rest to the second.
 * A ring alone takes everything. */
unsigned NativeAdrenoSubmit::ringForPriority() const
{
    if(!preemption() || preempt_dead_ || table_mode_!=2)return 0;
    /* Mode 2 separates normal work from requested high priorities. */
    const int32_t p=next_priority_;
    return p==2 || p==3 || (preempt_setup_.mode>=2 && (p==1 || p<0))?1:0;
}
const NativeAdrenoSubmit::Job *NativeAdrenoSubmit::pendingOn(unsigned index)
{
    NativeAdrenoRing *const r=ring(index);
    uint32_t done=0;
    if(!r || r->fenceValue(&done))return nullptr;
    const Job *first=nullptr;
    for(const auto &job:jobs_)
        if(job.active && job.ring==index && (int32_t)(job.fence-done)>0 && (!first || (int32_t)(job.fence-first->fence)<0))first=&job;
    return first;
}
/* Switch by requested priority. Queue FIFO is preserved at submission; explicit cross-queue waits are resolved by the client.
 * IB handles describe command storage, not the resources it accesses, so they cannot prove dependencies. */
void NativeAdrenoSubmit::driveSwitch(const NativeAdrenoRingClock *clock)
{
    (void)clock;
    if(!preemption())return;
    /* A switch the interrupt saw finish (or that finished while its handler could not take the lock) is taken first. */
    if(preempt_.inFlight()) {
        if(!completeSwitch()) {
            /* The CP never finished a switch: no more are tried (the restart in recover() brings the CP back). */
            if(preempt_.timedOut(PreemptSwitchTimeoutUs)) {
                uint32_t progress[6]={};
                (void)ring(0)->progressState(progress);
                preempt_.noteTimeout(progress);
                markPreemptDead(2);
            }
            return;
        }
    }
    if(preempt_dead_)return;
    const uint32_t loaded=preempt_.loaded();
    const uint64_t now=clock_now_?clock_now_(clock_cookie_):0;
    if(loaded==1 && now && now<low_slice_until_ && pendingOn(1))return;
    /* Ring 0 is the high ring: while it has work the CP does not leave it for the low ring, and it takes the CP back from the low ring as
     * soon as it has some. The low ring's work still gets the GPU when the high ring is idle, and after it has waited PreemptAgingUs. */
    const Job *const high=pendingOn(0);
    for(unsigned i=0;i<ring_count_;++i) {
        if(i==loaded)continue;
        /* The oldest job waiting on `i` (one the ring's CP has not finished) and whether its buffers are clear of the running ring's. */
        const Job *const first=pendingOn(i);
        if(!first)continue;
        if(i!=0 && high) {
            const uint64_t since=first->submit_us>low_service_us_?first->submit_us:low_service_us_;
            if(!(now && since && now-since>PreemptAgingUs))continue;
        }
        /* The incoming ring's preemption record keeps what it was given at setup and what the CP saved into it when it switched the
         * ring out (read pointer, info, errno); only the write pointer the CP resumes at is given again before every switch. */
        NativeAdrenoRing *const incoming=ring(i);
        if(!incoming || !preempt_setup_.pages.record_cpu[i] || !preempt_setup_.pages.smmu_cpu[i])continue;
        (void)incoming->writePreemptWptr(preempt_setup_.pages.record_cpu[i]);
        /* Restore the table at the saved CP position. Queued work may name a later VM. */
        uint64_t ttbr0=0;
        if(incoming->executedTable(&ttbr0)) {markPreemptDead(5);return;}
        (void)NativeAdrenoPreempt::writeSmmuInfo(preempt_setup_.pages.smmu_cpu[i],ttbr0,uint32_t(ttbr0>>48),0);
        if(preempt_.trigger(i,true)) {aging_grant_=i==1 && high;ring(0)->setCurrent(false);ring(1)->setCurrent(false);return;}
        /* The trigger itself refused (a register write failed): the second ring cannot be reached, so it is given up at once and the
         * jobs already queued on it are replayed by the restart the hang check asks for. */
        preempt_.noteSkipped();
        markPreemptDead(1);
        return;
    }
}
/* The interrupt's side: a completed switch makes its ring the loaded one and gives that ring's write pointer. */
bool NativeAdrenoSubmit::completeSwitch()
{
    if(!preemption() || !preempt_.inFlight())return false;
    if(!preempt_.complete())return false;
    NativeAdrenoRing *const now=ring(preempt_.loaded());
    for(unsigned i=0;i<ring_count_;++i)ring(i)->setCurrent(false);
    if(!now) {markPreemptDead(6);return false;}
    now->setCurrent(true);
    if(now->restoreWptr()) {markPreemptDead(6);return false;}
    preempt_.noteRestoredWptr();
    if(!preempt_.releaseKeepalive()) {markPreemptDead(7);return false;}
    if(preempt_.loaded()==1) {
        low_service_us_=clock_now_?clock_now_(clock_cookie_):0;
        low_slice_until_=aging_grant_ && low_service_us_?low_service_us_+PreemptAgingSliceUs:0;
    }
    aging_grant_=false;
    return true;
}
bool NativeAdrenoSubmit::preemptIrq()
{
    if(!completeSwitch())return false;
    // Work arriving during the switch is reconsidered as soon as it completes.
    driveSwitch(nullptr);return true;
}
bool NativeAdrenoSubmit::fenceProgress(uint32_t *submitted,uint32_t *retired,uint32_t *rings)
{
    if(!attached_ || poisoned_ || !submitted || !retired)return false;
    uint32_t done[2]={},issued=fence_issued_;
    for(unsigned i=0;i<ring_count_;++i) {
        if(ring(i)->fenceValue(&done[i]))return false;
        if((int32_t)(ring(i)->lastSubmitted()-issued)>0)issued=ring(i)->lastSubmitted();
    }
    uint32_t prefix=issued;
    for(const auto &job:jobs_)if(job.active && (int32_t)(job.fence-done[job.ring])>0 &&
        (int32_t)((job.fence-1)-prefix)<0)prefix=job.fence-1;
    if(rings){rings[0]=done[0];rings[1]=done[1];}
    *submitted=issued;*retired=prefix;return true;
}
bool NativeAdrenoSubmit::ownerFenceProgress(int32_t owner,uint32_t *submitted,uint32_t *retired,uint32_t *rings)
{
    if(!attached_ || poisoned_ || !submitted || !retired || owner<=0)return false;
    uint32_t done[2]={},issued=fence_issued_,newest=0;
    for(unsigned i=0;i<ring_count_;++i) {
        if(ring(i)->fenceValue(&done[i]))return false;
        if((int32_t)(ring(i)->lastSubmitted()-issued)>0)issued=ring(i)->lastSubmitted();
    }
    uint32_t prefix=issued;
    for(const auto &job:jobs_)if(job.active && job.owner==owner) {
        if(!newest || (int32_t)(job.fence-newest)>0)newest=job.fence;
        if((int32_t)(job.fence-done[job.ring])>0 && (int32_t)((job.fence-1)-prefix)<0)prefix=job.fence-1;
    }
    if(rings){rings[0]=done[0];rings[1]=done[1];}
    *submitted=newest;*retired=prefix;return true;
}
IOReturn NativeAdrenoSubmit::setPreemption(NativeAdrenoRing *high,NativeAdrenoRing *low,const PreemptSetup &setup,bool on)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(outstanding())return kIOReturnBusy;
    if(!on) {preempt_on_=false;ring_count_=1;rings_[1]=nullptr;return kIOReturnSuccess;}
    if(!high || !low || high==low)return kIOReturnBadArgument;
    if(!high->preemption() || !low->preemption())return kIOReturnBadArgument;
    for(unsigned i=0;i<NativeAdrenoPreemptRingCount;++i)
        if(!setup.pages.record_cpu[i] || !setup.pages.smmu_cpu[i] ||
           !setup.pages.record[i] || !setup.pages.smmu_info[i])return kIOReturnBadArgument;
    if(!fence_tag_)fence_tag_=static_cast<uint32_t *>(IOMallocZero(sizeof(uint32_t)*FenceMap));
    if(!fence_ring_)fence_ring_=static_cast<uint8_t *>(IOMallocZero(FenceMap));
    if(!fence_tag_ || !fence_ring_)return kIOReturnNoMemory;
    /* Each ring's SMMU info and record, filled once here (the switch rewrites them before every move). */
    for(unsigned i=0;i<NativeAdrenoPreemptRingCount;++i) {
        NativeAdrenoRing *const r=i==0?high:low;
        const uint64_t ttbr0=table_vm_->ttbr0();
        if(!NativeAdrenoPreempt::writeSmmuInfo(setup.pages.smmu_cpu[i],ttbr0,uint32_t(ttbr0>>48),0))return kIOReturnBadArgument;
        if(r->resetExecutedTable(ttbr0))return kIOReturnIOError;
        (void)r->writePreemptRecord(setup.pages.record_cpu[i]);
    }
    rings_[0]=high;rings_[1]=low;ring_count_=2;
    gpuTraceEvent(GpuTraceConfig,0,2,setup.mode,table_mode_,PreemptSwitchTimeoutUs,PreemptAgingUs,PreemptAgingSliceUs);
    high->setCurrent(true);low->setCurrent(false);
    preempt_setup_=setup;low_service_us_=low_slice_until_=0;aging_grant_=false;
    const IOReturn attached_preempt=preempt_.attach(&setup.io,setup.pages,0,setup.now,setup.clock);
    if(attached_preempt) {ring_count_=1;rings_[1]=nullptr;return attached_preempt;}
    preempt_on_=true;
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::release(Job &job)
{
    IOReturn status=kIOReturnSuccess;
    NativeAdrenoVm *vm=job.vm?job.vm:vm_;
    for(size_t i=0;i<job.count;++i) {
        IOReturn retired=vm->retireJobAfterCompletion(job.handles[i]);
        if(retired)status=retired;else ++stats_.references_retired;
    }
    if(status)return poison();
    if(vm->acquireImported())return poison();
    {
        uint64_t start=0,end=0;
        NativeAdrenoRing *r=ringOfFence(job.fence);
        const uint32_t stamped=r?r->timeline(job.fence,&start,&end):0;
        gpuTraceEvent(GpuTraceRetire,job.owner,job.fence,job.queue,job.ring,job.submit_us,start,end,stamped,job.replays);
        if(native_adreno_tl_cap) {
            const uint32_t n=native_adreno_tl_count;volatile uint64_t *slot=native_adreno_tl[n&(native_adreno_tl_cap-1)];
            slot[0]=(uint64_t)job.fence|(uint64_t)job.count<<32|(uint64_t)stamped<<58;slot[1]=job.submit_us;
            slot[2]=start;slot[3]=end;slot[4]=(uint64_t)job.level|(uint64_t)(uint32_t)job.owner<<32;
            slot[5]=clock_now_?clock_now_(clock_cookie_):0;
            slot[6]=(uint64_t)job.ring|(uint64_t)uint8_t(job.priority+1)<<4|(uint64_t)job.role<<8|(uint64_t)job.loaded<<16|
                (uint64_t)job.flight<<20|(uint64_t)job.replays<<24;
            slot[7]=job.replay_us;
            native_adreno_tl_count=n+1;
        }
    }
    job={};return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::detach()
{
    if(poisoned_ || outstanding())return kIOReturnBusy;
    if(!attached_)return kIOReturnNotReady;
    attached_=false;vm_=nullptr;ring_=nullptr;return kIOReturnSuccess;
}
bool NativeAdrenoSubmit::queueOutstanding(uint64_t queue) const
{
    return rangeOutstanding(queue,1);
}
bool NativeAdrenoSubmit::rangeOutstanding(uint64_t first,uint64_t count) const
{
    for(const auto &job:jobs_)if(job.active && job.queue-first<count)return true;
    return false;
}
size_t NativeAdrenoSubmit::outstanding() const
{
    size_t count=0;for(const auto &job:jobs_)if(job.active)++count;return count;
}
IOReturn NativeAdrenoSubmit::submit(const NativeAdrenoSubmitBuffer *buffers,size_t count,
    uint64_t queue,uint32_t *fence)
{
    return submit(nullptr,buffers,count,queue,fence,nullptr);
}
/* The last three submissions' first 512 bytes of IB, for the fault log. */
struct IbSnapshot {uint64_t iova;uint32_t bytes;uint32_t words[128];};
static IbSnapshot g_ibRing[3];
/* The words of the last three submissions that share the fault address's low 20 bits, in slot with
 * g_ibRing: the fault is read asynchronously, so the frame that carried the value is the one whose
 * hits are printed beside it. */
/* Every buffer of the last three submissions, so a CP position can be matched against the
 * second or third buffer as well as the first. */
struct IbBuffer {uint64_t iova;uint32_t bytes;};
struct IbBufferSet {uint32_t n;IbBuffer buf[16];};
static IbBufferSet g_ibBuffers[3];
struct IbHit {uint32_t buf;uint32_t off;uint32_t ctx_off;uint64_t value;uint32_t ctx[32];};
struct IbHitSet {uint64_t iova;uint32_t n;uint32_t bytes;IbHit hit[8];};
static IbHitSet g_ibHits[3];

/* Scan one IB for the words carrying the fault's low 20 bits and record the record around each.
 * A CP_INDIRECT_BUFFER packet is followed one level down: the address a fault lands on can live in
 * a sub-IB that the submitted top-level stream only names, and that is where a 32-bit address
 * (high half zero) would show up. */
static void NativeAdrenoScanIb(NativeAdrenoVm *vm,uint64_t iova,uint64_t bytes,unsigned depth,
    IbHitSet &hits,uint32_t &hit_logs)
{
    uint32_t words[128];
    for(uint64_t at=0;at<bytes;at+=sizeof(words)) {
        const size_t n=(size_t)((bytes-at)/4<128?(bytes-at)/4:128);
        if(vm->peekWords(iova+at,words,n)!=kIOReturnSuccess) {
            if(!depth)IOLog("MARBLE IB SCAN: unreadable at=%llu\n",(unsigned long long)at);
            break;
        }
        for(size_t k=0;k<n;++k) {
            const uint32_t w=words[k];
            uint64_t value=0;
            if(w==UINT32_C(0xc002c000)||w==UINT32_C(0x6002c000)||(w&UINT32_C(0xfffff))==UINT32_C(0x2c000))value=w;
            else if(k+1<n) {
                const uint64_t pair=(uint64_t)w|((uint64_t)words[k+1]<<32);
                if((pair&UINT64_C(0xfffff))==UINT64_C(0x2c000)&&(pair>>32))value=pair;
            }
            if(value) {
                const uint64_t here=at+4*k;
                if(hits.n<8) {
                    IbHit &h=hits.hit[hits.n++];
                    h.buf=depth;h.off=(uint32_t)here;h.value=value;
                    /* The record the value sits in: 64 bytes either side, read back so the fault
                     * can print the descriptor, not just the one matching word. */
                    const uint64_t start=here>=UINT64_C(64)?here-64:0;
                    const size_t want=(size_t)((bytes-start)/4<32?(bytes-start)/4:32);
                    h.ctx_off=(uint32_t)start;
                    for(size_t c=0;c<32;++c)h.ctx[c]=0;
                    if(want)(void)vm->peekWords(iova+start,h.ctx,want);
                }
                if(hit_logs<24) {
                    ++hit_logs;
                    IOLog("MARBLE IB HIT: depth=%u iova=%#llx off=%llu value=%#llx\n",depth,
                        (unsigned long long)iova,(unsigned long long)here,(unsigned long long)value);
                }
            }
            /* Follow a packet down only where its own encoding says where the target is. A
             * generic "first payload word looks like an address" rule reads CP_SET_DRAW_STATE
             * wrong - its payload starts with a count/flags word - and then claims coverage of
             * state groups it never walked. */
            if(depth<2 && (w>>28)==7) {
                const uint32_t opcode=(w>>16)&UINT32_C(0x7f),len=(w&UINT32_C(0x3fff));
                uint32_t p[8];
                const uint32_t want=len<8?len:8;
                if(len && vm->peekWords(iova+at+4*k+4,p,want)==kIOReturnSuccess) {
                    /* CP_INDIRECT_BUFFER (0x3f) and its chained form: {addr_lo, addr_hi, dwords}. */
                    if((opcode==0x3f||opcode==0x57) && len>=3) {
                        const uint64_t addr=(uint64_t)p[0]|((uint64_t)p[1]<<32);
                        const uint64_t dwords=p[2];
                        if(addr>=UINT64_C(0x100000000) && addr<UINT64_C(0x10000000000) &&
                            dwords && dwords<=UINT64_C(0x40000)) {
                            static uint32_t ib_logs;
                            if(ib_logs<16) {
                                ++ib_logs;
                                IOLog("MARBLE IB INDIRECT: depth=%u op=%#x addr=%#llx dwords=%llu\n",
                                    depth,opcode,(unsigned long long)addr,(unsigned long long)dwords);
                            }
                            const uint32_t before=hits.n;
                            NativeAdrenoScanIb(vm,addr,dwords*4,depth+1,hits,hit_logs);
                            if(hits.n!=before)
                                IOLog("MARBLE IB INDIRECT HIT: depth=%u addr=%#llx\n",depth,
                                    (unsigned long long)addr);
                        }
                    } else if(opcode==0x43 && len>=3) {
                        /* CP_SET_DRAW_STATE: `len` dwords of 3-dword entries
                         * {count|flags, addr_lo, addr_hi}. COUNT is in dwords; SYSMEM (bit 31)
                         * means the target is a client VA, otherwise it is GMEM state we cannot
                         * read from here and must not pretend to have walked. */
                        static uint32_t ds_logs;
                        for(uint32_t e=0;e+2<len;e+=3) {
                            uint32_t ent[3];
                            if(vm->peekWords(iova+at+4*k+4+4*e,ent,3)!=kIOReturnSuccess)break;
                            const uint32_t count=ent[0]&UINT32_C(0x3ffff);
                            const bool sysmem=(ent[0]>>31)&1;
                            const uint64_t addr=(uint64_t)ent[1]|((uint64_t)ent[2]<<32);
                            if(ds_logs<24) {
                                ++ds_logs;
                                IOLog("MARBLE IB DRAWSTATE: depth=%u w0=%08x group=%u sysmem=%u addr=%#llx dwords=%u\n",
                                    depth,ent[0],(unsigned)((ent[0]>>18)&UINT32_C(0x7ff)),(unsigned)sysmem,
                                    (unsigned long long)addr,count);
                            }
                            if(!sysmem || !count || count>UINT32_C(0x40000))continue;
                            if(addr<UINT64_C(0x100000000) || addr>=UINT64_C(0x10000000000))continue;
                            const uint32_t before=hits.n;
                            NativeAdrenoScanIb(vm,addr,(uint64_t)count*4,depth+1,hits,hit_logs);
                            if(hits.n!=before)
                                IOLog("MARBLE IB DRAWSTATE HIT: depth=%u addr=%#llx\n",depth,
                                    (unsigned long long)addr);
                        }
                    } else if(opcode==0x2f || opcode==0x31) {
                        /* CP_SET_BIN_DATA5 / CP_START_BIN: bound-render state, whose payload is a
                         * bin header, not an address; recorded verbatim so it can be decoded later. */
                        static uint32_t bin_logs;
                        if(bin_logs<8) {
                            ++bin_logs;
                            IOLog("MARBLE IB BIN: depth=%u op=%#x len=%u w0=%08x w1=%08x w2=%08x\n",
                                depth,opcode,len,p[0],p[1],p[2]);
                        }
                    }
                }
            }
        }
    }
}
/* The value the SMMU faulted at, written by the VM before it calls the dump; 0 when unknown. */
extern "C" uint64_t native_adreno_fault_address;

/* The CP's position inside the stream it was running: base plus the bytes it has not consumed yet.
 * When that stream is one of the last three submissions, the words at the position are the command
 * the fault surfaced on, which is what a borrowed address has to be traced back to. */
extern "C" void NativeAdrenoCpPosDump(NativeAdrenoVm *vm,uint64_t base,uint32_t remaining)
{
    if(!vm || !base || (base&3))return;
    for(unsigned i=0;i<3;++i) {
        const IbBufferSet &set=g_ibBuffers[i];
        for(uint32_t b=0;b<set.n;++b) {
            const IbBuffer &ib=set.buf[b];
            if(ib.iova!=base || !ib.bytes)continue;
            if(remaining>ib.bytes) {
                IOLog("MARBLE CP POS: sub=%u buf=%u iova=%#llx bytes=%u rem=%u (over)\n",i,b,
                    (unsigned long long)base,(unsigned)ib.bytes,(unsigned)remaining);
                return;
            }
            const uint64_t at=((uint64_t)ib.bytes-remaining)&~UINT64_C(3);
            IOLog("MARBLE CP POS: sub=%u buf=%u iova=%#llx bytes=%u at=%llu rem=%u\n",i,b,
                (unsigned long long)base,(unsigned)ib.bytes,(unsigned long long)at,(unsigned)remaining);
            uint32_t words[32];
            const size_t n=(size_t)((ib.bytes-at)/4<32?(ib.bytes-at)/4:32);
            if(n && vm->peekWords(base+at,words,n)==kIOReturnSuccess)
                for(size_t k=0;k+3<n;k+=4)
                    IOLog("MARBLE CPPOS%zu: %08x %08x %08x %08x\n",k,words[k],words[k+1],words[k+2],words[k+3]);
            return;
        }
    }
    IOLog("MARBLE CP POS: ib=%#llx not in the last three submissions\n",(unsigned long long)base);
}

extern "C" void NativeAdrenoFaultIbDump(void)
{
    /* A fault whose low 20 bits are shared by several clients means the stream carries an address with
     * that offset: name every word of the last submissions that has those low bits, wherever it sits. */
    const uint32_t low=native_adreno_fault_address?(uint32_t)(native_adreno_fault_address&0xfffff):0;
    for(unsigned i=0;i<3;++i) {
        const IbSnapshot &snap=g_ibRing[i];
        if(!snap.bytes)continue;
        IOLog("MARBLE FAULT IB%u: iova=%#llx bytes=%u\n",i,(unsigned long long)snap.iova,snap.bytes);
        /* The whole-buffer scan recorded for this submission, not just its first 512 bytes. */
        {
            const IbHitSet &hs=g_ibHits[i];
            if(hs.n) {
                /* Three different claims, counted apart so the log cannot be read as "the fault
                 * address is in the stream" when only its low 20 bits matched. */
                unsigned exact=0,lowword=0,partial=0;
                for(uint32_t h=0;h<hs.n && h<8;++h) {
                    const uint64_t v=hs.hit[h].value;
                    if(native_adreno_fault_address && v==native_adreno_fault_address)++exact;
                    else if((uint32_t)v==(uint32_t)native_adreno_fault_address)++lowword;
                    else ++partial;
                }
                IOLog("MARBLE FAULT HITS: ib=%u iova=%#llx n=%u exact64=%u lowdword=%u partial20=%u far=%#llx\n",
                    i,(unsigned long long)hs.iova,(unsigned)hs.n,exact,lowword,partial,
                    (unsigned long long)native_adreno_fault_address);
                for(uint32_t h=0;h<hs.n && h<8;++h) {
                    const uint64_t v=hs.hit[h].value;
                    const char *kind=(native_adreno_fault_address && v==native_adreno_fault_address)?"exact64":
                        ((uint32_t)v==(uint32_t)native_adreno_fault_address?"lowdword":"partial20");
                    IOLog("MARBLE FAULT HIT: ib=%u buf=%u off=%u value=%#llx kind=%s\n",i,hs.hit[h].buf,
                        hs.hit[h].off,(unsigned long long)v,kind);
                }
                /* Once, on the first fault: the bytes around each hit, so the record the value
                 * belongs to can be decoded offline instead of guessed from one word. */
                static bool ctx_dumped;
                if(!ctx_dumped) {
                    for(uint32_t h=0;h<hs.n && h<8;++h) {
                        IOLog("MARBLE FAULT CTX: ib=%u off=%u base=%u\n",i,hs.hit[h].off,hs.hit[h].ctx_off);
                        for(size_t c=0;c<32;c+=4)
                            IOLog("MARBLE CTX%zu: %08x %08x %08x %08x\n",c,hs.hit[h].ctx[c],
                                hs.hit[h].ctx[c+1],hs.hit[h].ctx[c+2],hs.hit[h].ctx[c+3]);
                    }
                    ctx_dumped=true;
                }
            }
        }
        if(low) {
            for(size_t k=0;k<128 && k*4<snap.bytes;++k) {
                const uint32_t w=snap.words[k];
                if((w&0xfffffu)!=low)continue;
                IOLog("MARBLE FAULT CAND: ib=%u word=%zu value=%#x lo_test=%#llx\n",i,k,(unsigned)w,
                    (unsigned long long)native_adreno_fault_address);
            }
            /* A 64-bit address may be split into two dwords: the pair whose low dword carries the bits. */
            for(size_t k=0;k+1<128 && (k+1)*4<snap.bytes;++k) {
                const uint64_t pair=(uint64_t)snap.words[k]|((uint64_t)snap.words[k+1]<<32);
                if((pair&0xfffffu)==low && (pair>>32))
                    IOLog("MARBLE FAULT CAND64: ib=%u word=%zu value=%#llx\n",i,k,(unsigned long long)pair);
            }
        }
        for(size_t k=0;k<128;k+=4) {
            if(k*4>=snap.bytes)break;
            IOLog("MARBLE FIB%u: %08x %08x %08x %08x\n",(unsigned)k,snap.words[k],snap.words[k+1],
                snap.words[k+2],snap.words[k+3]);
        }
    }
}

IOReturn NativeAdrenoSubmit::submit(NativeAdrenoVm *vm,const NativeAdrenoSubmitBuffer *buffers,size_t count,
    uint64_t queue,uint32_t *fence,const NativeAdrenoRingClock *clock)
{
    if(!fence)return kIOReturnBadArgument;*fence=0;
    native_adreno_installed_table=ring(0)?ring(0)->table():0;
    /* Which address space each submission runs in, where its first IB lives, and whether the
     * stream carries the address this board has faulted at: a value present in the IB is the
     * driver's, one absent from every IB is the command processor's own (a base plus an offset).
     * The first twelve submissions also print 512 bytes of their first IB, for decoding. */
    {
        static uint32_t traced;
        if(vm) {
            static uint32_t ringAt;
            const unsigned slot=ringAt++%3;
            /* The last three submissions' first 512 bytes, kept so that a fault (which the caller
             * sees only as an address) can be printed beside the stream that caused it. Every
             * submission refreshes it: the fault can happen long after the twelfth. */
            if(count) {
                IbSnapshot &snap=g_ibRing[slot];
                snap.iova=buffers[0].iova;snap.bytes=uint32_t(buffers[0].bytes);
                for(size_t k=0;k<128;++k)snap.words[k]=0xdeadbeefu;
                const size_t n=(size_t)(buffers[0].bytes/4<128?buffers[0].bytes/4:128);
                if(n) (void)vm->peekWords(buffers[0].iova,snap.words,n);
            }
            {
                IbBufferSet &set=g_ibBuffers[slot];
                set.n=0;
                for(size_t b=0;b<count && b<16;++b) {
                    set.buf[set.n].iova=buffers[b].iova;
                    set.buf[set.n].bytes=uint32_t(buffers[b].bytes);
                    ++set.n;
                }
            }
            if(traced<12) {
                ++traced;
                IOLog("MARBLE SUBMIT VM: n=%u vm=%p kernel=%u queue=%llu count=%zu iova=%#llx bytes=%llu\n",
                    traced,vm,(unsigned)(vm==vm_),(unsigned long long)queue,count,
                    count?(unsigned long long)buffers[0].iova:0ull,count?(unsigned long long)buffers[0].bytes:0ull);
            }
            /* The fault this board has seen keeps its low 20 bits (0x2c000) and changes only above
             * them, so the offending address is computed, not printed: scan every word of every
             * submission (the whole IB, not its first 512 bytes) for those bits, and keep this
             * submission's hits in the same slot as its snapshot so the fault prints the frame
             * that carried them. The first few are also named in the boot transcript. */
            static uint32_t hit_logs;
            IbHitSet &hits=g_ibHits[slot];
            hits.iova=count?buffers[0].iova:0;hits.bytes=count?uint32_t(buffers[0].bytes):0;hits.n=0;
            for(size_t b=0;b<count;++b)
                NativeAdrenoScanIb(vm,buffers[b].iova,buffers[b].bytes,0,hits,hit_logs);
        }
    }
    if(!vm)vm=vm_;
    NativeAdrenoVm *const vm_=vm;   /* this submission's VM: every vm_ below is the job's own */
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    const bool explicit_context=next_context_set_;
    const uint32_t requested_context=next_context_;
    next_context_set_=false;
    /* msm_ioctl_gem_submit refuses a VM a hang made unusable. */
    if(vm->unusable())return kIOReturnNotPermitted;
    if(!buffers || !count || count>SubmitMaxBuffers)return kIOReturnBadArgument;
    native_adreno_submit_ibs[0]=native_adreno_submit_ibs[0]+1;native_adreno_submit_ibs[1]=native_adreno_submit_ibs[1]+(uint32_t)count;
    if(count>native_adreno_submit_ibs[2])native_adreno_submit_ibs[2]=(uint32_t)count;
    if(count>16)native_adreno_submit_ibs[3]=native_adreno_submit_ibs[3]+1;
    /* Every buffer is validated against the live VM before any reference. */
    uint64_t *handles=scratch_handles_;size_t handle_count=0;
    uint32_t *words=scratch_words_;size_t word_count=0;
    static_assert(sizeof(scratch_words_)/sizeof(scratch_words_[0])>=SubmitMaxBuffers*(1+SubmitIbWords),"ring words");
    for(size_t i=0;i<count;++i) {
        const NativeAdrenoSubmitBuffer &buffer=buffers[i];
        if(!buffer.handle || !buffer.bytes || (buffer.bytes&3) || buffer.bytes>SubmitMaxIbBytes)
            return kIOReturnBadArgument;
        uint64_t iova=0;size_t bytes=0;unsigned permissions=0;
        IOReturn status=vm_->describe(buffer.handle,&iova,&bytes,&permissions);
        if(status)return status;
        if(!(permissions&ArmSmmu4KRead) || buffer.iova<iova ||
            buffer.iova-iova>bytes || buffer.bytes>bytes-(buffer.iova-iova))return kIOReturnBadArgument;
        uint32_t header=0;
        if(AdrenoPM4Type7(SubmitIndirectBuffer,SubmitIbWords,&header)!=AdrenoPM4Success)
            return poison();
        words[word_count++]=header;
        words[word_count++]=(uint32_t)buffer.iova;
        words[word_count++]=(uint32_t)(buffer.iova>>32);
        words[word_count++]=(uint32_t)(buffer.bytes/4);
        bool known=false;
        for(size_t j=0;j<handle_count;++j)if(handles[j]==buffer.handle) {known=true;break;}
        if(!known)handles[handle_count++]=buffer.handle;
    }
    IOReturn swept=retireCompleted();
    if(swept)return swept;
    Job *job=free();
    if(!job)return kIOReturnNoMemory;
    for(size_t i=0;i<handle_count;++i) {
        IOReturn status=vm_->holdJob(handles[i]);
        if(status) {
            while(i) {vm_->retireJobAfterCompletion(handles[--i]);++stats_.references_retired;}
            return status;
        }
        ++stats_.references_held;
    }
    uint32_t value=0;
    /* int-070: the first IB word as the kernel's cacheable alias and DRAM see it before any maintenance, then DRAM after the CPU
     * caches over every mapped BO are cleaned and invalidated. The board shows the last submission's record on a stall. */
    uint32_t cached=~0u,before=~0u,ignored=0,after=~0u;
    /* Write-combined stores this CPU made before the call (the client's command words) complete before anything below. */
    __asm__ volatile("dsb sy":::"memory");
    /* int-098/099: with write-combined user BOs and no maintenance the CP stopped at the end of the first IB, as in int-065..069 when an
     * IB sat in a CPU cache. While write-combined BOs are trusted, every line of this submission's IBs is compared as a CPU cache and
     * DRAM hold it (bounded). A dirty line means a client view still caches its BOs: maintain every BO from now on, this submission
     * included (the audit already wrote the IB lines back; the rest of the BOs may hold more). */
    if(vm_->writeCombinedTrusted()) {
        /* int-100: the dirty IB page was back at XNU's default (cacheable) attribute. Write-combine every such page again first; the
         * pmap writes its lines back on the way, so the audit below should then find none. */
        uint32_t reset=0;
        IOReturn audited=vm_->reassertWriteCombined(&reset);
        native_adreno_wc_audit[5]=native_adreno_wc_audit[5]+reset;
        uint32_t lines=0,dirty=0,stale=0;size_t budget=SubmitAuditBytes;
        /* The re-assertion above is the correction and runs every time; the audit only detects. It found no dirty line in int-141's
         * 133798 nor in i566's 2765132 (1358 audits of every eighth submission, about 2 ms each under the publish lock, so every eighth
         * frame of every client waited), so only the first 16 submissions are compared now. */
        ++audit_tick_;
        const bool audit_now=audit_tick_<=16;
        if(!audit_now)budget=0;
        for(size_t i=0;i<count && budget && !audited;++i) {   /* a failed re-assertion skips the audit and ends the trust */
            const size_t bytes=buffers[i].bytes<budget?(size_t)buffers[i].bytes:budget;
            audited=vm_->auditRange(buffers[i].iova,bytes,&lines,&dirty,&stale);budget-=bytes;
        }
        if(audit_now && audited!=kIOReturnUnsupported) {   /* no board hook (host): nothing to compare */
            native_adreno_wc_audit[0]=native_adreno_wc_audit[0]+1;
            native_adreno_wc_audit[1]=native_adreno_wc_audit[1]+lines;
            native_adreno_wc_audit[2]=native_adreno_wc_audit[2]+dirty;
            native_adreno_wc_audit[3]=native_adreno_wc_audit[3]+stale;
            if(audited)native_adreno_wc_audit[4]=audited;
        }
        if(dirty || (audited && audited!=kIOReturnUnsupported)) {
            vm_->distrustWriteCombined();
            native_adreno_wc_distrusted=native_adreno_coherence[0]+1;
        }
    }
    /* The coherence sample reads the first IB's word through a fresh uncached mapping before and after the publication: every 64th
     * submission only (two such mappings per submission were CPU time on every frame). */
    static uint32_t coherence_turn;
    const bool sample=!(coherence_turn++&63);
    if(sample)(void)vm_->sampleWord(buffers[0].iova,&cached,&before);
    IOReturn status=vm_->publishMapped();
    if(!status && sample) {
        (void)vm_->sampleWord(buffers[0].iova,&ignored,&after);
        native_adreno_coherence[0]=native_adreno_coherence[0]+1;
        native_adreno_coherence[1]=cached;native_adreno_coherence[2]=before;native_adreno_coherence[3]=after;
        if(cached!=before || before!=after) {
            if(!native_adreno_coherence[4]) {
                native_adreno_coherence[5]=cached;native_adreno_coherence[6]=before;native_adreno_coherence[7]=after;
            }
            native_adreno_coherence[4]=native_adreno_coherence[4]+1;
        }
    }
    /* No TLB invalidation before a submission: a map fills only invalid leaves (no TLB holds an invalid descriptor), an unmap drops
     * its own pages before it returns, and the tables above the leaves never change. The TLBIALL here emptied the GPU's TLB on every
     * submission (10944 in i568), so each frame began with page walks. A stalled fence still invalidates (below). */
    if(status) {
        for(size_t i=0;i<handle_count;++i) {vm_->retireJobAfterCompletion(handles[i]);++stats_.references_retired;}
        return status;
    }
    /* The ring this job goes to (the first ring alone unless the board turned the switch on). */
    unsigned index=preemption()?ringForPriority():0;
    /* A priority change cannot overtake this queue's earlier submissions. It moves
     * rings once its outstanding prefix has completed. Queue IDs are globally scoped. */
    for(const auto &earlier:jobs_)
        if(earlier.active && earlier.queue==queue) {index=earlier.ring;break;}
    NativeAdrenoRing *const target=ring(index);
    {
        const uint32_t slot=native_adreno_ib_log_count&3;uint32_t head[28];
        (void)vm_->peekWords(buffers[0].iova,head,28);
        native_adreno_ib_log[slot][0]=target->lastSubmitted()+1;native_adreno_ib_log[slot][1]=(uint32_t)buffers[0].iova;
        native_adreno_ib_log[slot][2]=(uint32_t)(buffers[0].iova>>32);native_adreno_ib_log[slot][3]=(uint32_t)buffers[0].bytes;
        for(unsigned i=0;i<28;++i)native_adreno_ib_log[slot][4+i]=head[i];
        native_adreno_ib_log_count=native_adreno_ib_log_count+1;
    }
    target->useContext(explicit_context?requested_context:ring(0)->context());
    status=useVm(vm,clock,index);
    if(status) {
        for(size_t i=0;i<handle_count;++i) {vm_->retireJobAfterCompletion(handles[i]);++stats_.references_retired;}
        return status;
    }
    /* One numbering for both rings: a fence tells its own ring, and a switch's arrival retires the jobs queued behind it. */
    /* The board's earlier submissions (the CP init and the probes) numbered themselves on the first ring: the next number is above
     * every ring's newest, and above the last this object handed out. */
    uint32_t base=fence_issued_;
    for(unsigned i=0;i<ring_count_;++i)if((int32_t)(ring(i)->lastSubmitted()-base)>0)base=ring(i)->lastSubmitted();
    const uint32_t number=(value=base)+1;
    status=preemption()?target->submitFramed(words,word_count,number,&value):target->submitFramed(words,word_count,&value);
    if(status) {
        if(!value)fence_issued_=base;
        /* A poisoned ring may already have consumed the WPTR write, so the
         * referenced buffers cannot be retired here. */
        if(target->poisoned()) {
            *job=Job{};++stats_.poisoned_jobs;
            for(size_t i=0;i<handle_count;++i)job->handles[i]=handles[i];
            job->count=handle_count;job->queue=queue;job->active=true;job->vm_next=vm_->nextHandle();job->vm=vm;
            return poison();
        }
        while(handle_count) {vm_->retireJobAfterCompletion(handles[--handle_count]);++stats_.references_retired;}
        /* No room in the ring yet: the caller waits for an earlier job and submits again. */
        return status==kIOReturnNoResources?kIOReturnBusy:status;
    }
    for(size_t i=0;i<handle_count;++i)job->handles[i]=handles[i];
    job->count=handle_count;job->fence=value;job->queue=queue;job->active=true;job->vm_next=vm_->nextHandle();job->vm=vm;
    job->context=target->context();job->word_count=word_count;job->ring=uint8_t(index);
    job->priority=int8_t(next_priority_);job->role=uint8_t(next_role_);
    job->loaded=uint8_t(preemption()?preempt_.loaded():0);job->flight=preemption() && preempt_.inFlight()?1:0;
    if(preemption()) {fence_issued_=value;noteFence(value,uint8_t(index));}
    job->submit_us=clock && clock->now_us?clock->now_us(clock->cookie):0;
    if(clock && clock->now_us) {clock_now_=clock->now_us;clock_cookie_=clock->cookie;}
    job->level=&native_gpu_dcvs?native_gpu_dcvs[1]:0;
    job->owner=next_owner_;next_owner_=0;
    gpuTraceEvent(GpuTraceSubmit,job->owner,value,queue,index,job->priority,job->role,job->loaded,job->flight,job->context,job->submit_us,handle_count);
    for(size_t i=0;i<word_count;++i)job->words[i]=words[i];
    ++stats_.submissions;
    if(outstanding()>stats_.peak_jobs)stats_.peak_jobs=outstanding();
    *fence=value;
    driveSwitch(clock);
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::observeFence(uint32_t fence,const NativeAdrenoRingClock *clock,
    uint32_t timeout_us)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(!fence)return kIOReturnBadArgument;
    if(preemption() && fence_issued_ && (int32_t)(fence-fence_issued_)<=0 && !find(fence))return kIOReturnSuccess;
    driveSwitch(clock);
    NativeAdrenoRing *const r=ringOfFence(fence);
    if(!r)return kIOReturnBadArgument;
    const NativeAdrenoRingFence result=r->observeFence(fence,clock,timeout_us,nullptr);
    if(result==NativeAdrenoRingFencePoisoned)return poison();
    if(result==NativeAdrenoRingFenceArgument)return kIOReturnBadArgument;
    if(result==NativeAdrenoRingFenceTimeout)return kIOReturnTimeout;
    return kIOReturnSuccess;
}
/* A stage runs once per stalled fence: when the stage before it has run and the fence has been pending long enough. */
static bool stage_due(uint32_t stage,uint32_t before,uint64_t pending,uint64_t after_us)
{
    return stage==before && pending>=after_us;
}
/* The CP snapshot is taken at 50 ms and at 1 s of one stall. */
static uint32_t stall_snapshots;
static bool snapshot_due(uint32_t *taken,uint64_t pending)
{
    const uint32_t want=pending>=1000000?2:pending>=50000?1:0;
    if(want<=*taken)return false;
    *taken=want;return true;
}
void NativeAdrenoSubmit::noteStall(uint32_t observed,const NativeAdrenoRingClock *clock)
{
    const uint32_t next=observed+1;   /* the fence the CP is working on */
    const uint64_t now=clock && clock->now_us?clock->now_us(clock->cookie):0;
    /* The ring that fence's job ran on; the first ring when the fence is not one of this submit object's. */
    NativeAdrenoRing *const stalled=ringOfFence(next)?ringOfFence(next):ring(0);
    auto log=[&](uint32_t fence,uint32_t event,uint64_t pending,uint32_t before_r,uint32_t before_w) {
        const uint32_t n=native_adreno_stall_log_count;volatile uint64_t *slot=native_adreno_stall_log[n&31];
        const Job *owner=find(fence);
        slot[0]=now;slot[1]=fence;slot[2]=(uint64_t)event|(uint64_t)stall_timeouts<<8;slot[3]=pending;
        slot[4]=(uint64_t)before_r|(uint64_t)before_w<<16|(uint64_t)stalled->readPointer()<<32|(uint64_t)(stalled->writePointer()&0xffff)<<48;
        slot[5]=owner?owner->queue:0;slot[6]=owner?(owner->handles[0]&0xffffffffffffull)|(uint64_t)owner->count<<48:0;slot[7]=n;
        native_adreno_stall_log_count=n+1;
    };
    if(next!=stall_fence) {
        if(stall_timeouts && now) {
            const uint64_t ms=(stall_last_us-stall_began_us)/1000;
            uint32_t bucket=0;while(bucket<7 && ms>=(1ull<<bucket))++bucket;
            native_adreno_fence_pending[bucket]=native_adreno_fence_pending[bucket]+1;
            if(stall_last_us-stall_began_us>=1000)log(stall_fence,0,stall_last_us-stall_began_us,0,0);   /* shorter ends are ordinary jobs */
        }
        stall_began_us=now;stall_snapshots=0;
        /* The CP moved on: what the stall that just ended took to clear. [9] first-stage recoveries, [10] second, [11] third, [12] timeouts of the longest. */
        if(stall_stage && stall_timeouts) {
            native_adreno_unstick[8+stall_stage]=native_adreno_unstick[8+stall_stage]+1;
            if(stall_timeouts>native_adreno_unstick[12])native_adreno_unstick[12]=stall_timeouts;
        }
        stall_fence=next;stall_timeouts=0;stall_stage=0;
    }
    stall_last_us=now;
    const uint64_t pending=now-stall_began_us;
    /* A fence that stops while the CP sits idle with work in the ring (int-317 hung with RBBM idle, RPTR short of WPTR, both threads at the same
     * cache clean) is nearly always a write pointer the CP never took: giving it again after a few waits ends it in a couple of milliseconds
     * (i343: 206 of 213 stalls ended at the second stage, 60 to 85 ms each, most of it the 100 waits before the write). After 10 waits now:
     * i469 stalled 143 times in about 200 s, each a visible hitch. The same value written again changes nothing when the CP is busy. */
    /* After 10 waits the translations are dropped and the write pointer is given again. i494/i495 measured what ends these: a job lasts about
     * 5 ms against 1 ms waits, so most "stalls" are ordinary jobs still running; the write pointer is never dropped (fenced writes saw no
     * drop) and invalidating at map time changed nothing. i553: the handler ran on 6712 of 6911 jobs. It now waits for 50 ms without
     * progress, measured in time (a timed-out wait is one poll, 100 us or less), and so does the snapshot below. */
    if(now && stage_due(stall_stage,0,pending,50000)) {
        native_adreno_unstick[0]=native_adreno_unstick[0]+1;native_adreno_unstick[1]=stall_fence;stall_stage=1;
        const uint32_t r0=stalled->readPointer(),w0=stalled->writePointer()&0xffff;
        (void)vm_->invalidateTlb();(void)stalled->kick();
        log(stall_fence,1,pending,r0&0xffff,w0);
    }
    /* Still stopped well after that: the way a6xx drains the bus before a reset, which lets a write that was never acknowledged end. */
    if(now && stage_due(stall_stage,1,pending,200000)) {
        uint32_t ack[2]={};
        native_adreno_unstick[4]=native_adreno_unstick[4]+1;native_adreno_unstick[7]=stall_fence;stall_stage=3;
        const uint32_t r0=stalled->readPointer(),w0=stalled->writePointer()&0xffff;
        (void)stalled->drainBus(ack);
        native_adreno_unstick[5]=ack[0];native_adreno_unstick[6]=ack[1];
        log(stall_fence,3,pending,r0&0xffff,w0);
    }
    ++stall_timeouts;
    if(!now || !snapshot_due(&stall_snapshots,pending))return;
    uint32_t words[NativeAdrenoRingStallWords]={},fault[4]={};
    if(stalled->stallState(words))return;
    log(next,4,pending,words[8]&0xffff,words[9]&0xffff);
    (void)vm_->faultState(fault);
    for(uint32_t i=0;i<4;++i)native_adreno_stall_mem[i]=fault[i];
    uint64_t ib=0;uint32_t size=0;
    /* The IBs are the stalled job's: read them through its address space (the kernel's maps none of a client's BOs). */
    const Job *job=find(next);
    const NativeAdrenoVm *space=job && job->vm?job->vm:vm_;
    if(!stalled->ibBefore(words[8],&ib,&size))peekIb(space,ib,size,words[12],&native_adreno_stall_mem[4]);
    else peekFetch(space,(uint64_t)words[11]<<32|words[10],&native_adreno_stall_mem[4]);
    if(!stalled->ibBefore(words[16],&ib,&size))peekIb(space,ib,size,words[18],&native_adreno_stall_mem[4+17]);
    else peekFetch(space,(uint64_t)words[11]<<32|words[17],&native_adreno_stall_mem[4+17]);   /* BV IB1 base: the low word only */
    peekFetch(space,(uint64_t)words[21]<<32|words[20],&native_adreno_stall_mem[4+34]);
    {
        uint64_t brIb=(uint64_t)words[11]<<32|words[10],bvIb=(uint64_t)words[11]<<32|words[17];
        if(!stalled->ibBefore(words[8],&ib,&size))brIb=ib;
        if(!stalled->ibBefore(words[16],&ib,&size))bvIb=ib;
        native_adreno_stall_mem[55]=job?(uint32_t)job->vm_next:0;
        native_adreno_stall_mem[56]=(uint32_t)space->handleAt(brIb);
        native_adreno_stall_mem[57]=(uint32_t)space->handleAt(bvIb);
        native_adreno_stall_mem[58]=(uint32_t)space->handleAt((uint64_t)words[21]<<32|words[20]);
    }
    for(uint32_t i=0;i<NativeAdrenoRingStallWords;++i)native_adreno_stall[2+i]=words[i];
    native_adreno_stall[1]=stall_timeouts;
    native_adreno_stall[0]=next;
}
IOReturn NativeAdrenoSubmit::wait(uint32_t fence,const NativeAdrenoRingClock *clock,
    uint32_t timeout_us)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    Job *job=find(fence);
    if(preemption() && fence && fence_issued_ && (int32_t)(fence-fence_issued_)<=0 && !job)return kIOReturnSuccess;
    driveSwitch(clock);
    uint32_t observed=0;
    native_adreno_fence_wait[0]=native_adreno_fence_wait[0]+1;native_adreno_unstick[13]=timeout_us;
    NativeAdrenoRing *const r=job?ring(job->ring):ringOfFence(fence);
    if(!r)return kIOReturnBadArgument;
    if(!job) {
        native_adreno_fence_wait[6]=native_adreno_fence_wait[6]+1;
        const NativeAdrenoRingFence passed=r->observeFence(fence,clock,timeout_us,&observed);
        if(passed==NativeAdrenoRingFencePoisoned)return poison();
        if(passed==NativeAdrenoRingFenceArgument) {native_adreno_fence_wait[7]=fence;return kIOReturnBadArgument;}
        if(passed==NativeAdrenoRingFenceTimeout) {
            ++stats_.timeouts;
            native_adreno_fence_wait[1]=native_adreno_fence_wait[1]+1;native_adreno_fence_wait[2]=fence;native_adreno_fence_wait[3]=observed;
            native_adreno_fence_wait[4]=r->lastSubmitted();native_adreno_fence_wait[5]=r->completedFence();
            noteStall(observed,clock);
            return kIOReturnTimeout;
        }
        return kIOReturnSuccess;
    }
    const NativeAdrenoRingFence result=r->wait(fence,clock,timeout_us,&observed);
    if(result==NativeAdrenoRingFencePoisoned)return poison();
    if(result==NativeAdrenoRingFenceArgument) {native_adreno_fence_wait[7]=fence;return kIOReturnBadArgument;}
    if(result==NativeAdrenoRingFenceTimeout) {
        ++stats_.timeouts;
        native_adreno_fence_wait[1]=native_adreno_fence_wait[1]+1;native_adreno_fence_wait[2]=fence;native_adreno_fence_wait[3]=observed;
        native_adreno_fence_wait[4]=r->lastSubmitted();native_adreno_fence_wait[5]=r->completedFence();
        noteStall(observed,clock);
        return kIOReturnTimeout;
    }
    IOReturn status=release(*job);
    if(status)return status;
    ++stats_.completed;
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::waitAll(const NativeAdrenoRingClock *clock,uint32_t timeout_us)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    while(outstanding()) {
        Job *oldest=nullptr;
        for(auto &job:jobs_)if(job.active && (!oldest || job.fence-oldest->fence>0x80000000u))oldest=&job;
        const IOReturn status=wait(oldest->fence,clock,timeout_us);
        if(status)return status;
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::waitRange(uint64_t first,uint64_t count,const NativeAdrenoRingClock *clock,uint32_t timeout_us)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    while(rangeOutstanding(first,count)) {
        Job *oldest=nullptr;
        for(auto &job:jobs_)if(job.active && job.queue-first<count && (!oldest || job.fence-oldest->fence>0x80000000u))oldest=&job;
        const IOReturn status=wait(oldest->fence,clock,timeout_us);
        if(status)return status;
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::retireCompleted()
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    for(auto &job:jobs_) {
        if(!job.active)continue;
        NativeAdrenoRing *const r=ringOfFence(job.fence);
    const NativeAdrenoRingFence state=r?r->observeFence(job.fence,nullptr,0,nullptr):NativeAdrenoRingFenceArgument;
        if(state==NativeAdrenoRingFencePoisoned)return poison();
        if(state!=NativeAdrenoRingFenceComplete)continue;
        const IOReturn status=release(job);
        if(status)return status;
        ++stats_.completed;
    }
    /* A ring that went idle leaves the CP to the other ring's queued work (driveSwitch decides by priority). */
    driveSwitch(nullptr);
    return kIOReturnSuccess;
}
bool NativeAdrenoSubmit::madeProgress()
{
    if(progress_retries_>=3)return false;
    uint32_t state[6]={};
    if(ring(0)->progressState(state))return false;
    bool progress=false;
    for(unsigned i=0;i<6;++i)if(state[i]!=last_cp_[i])progress=true;
    for(unsigned i=0;i<6;++i)last_cp_[i]=state[i];
    if(!progress)return false;
    ++progress_retries_;
    return true;
}
IOReturn NativeAdrenoSubmit::hangCheck(bool *hung)
{
    if(!hung)return kIOReturnBadArgument;*hung=false;
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    // A fence interrupt can finish the loaded ring after the last submit or
    // waiter pass. Give the waiting ring its CP before judging it stranded.
    driveSwitch(nullptr);
    /* The newest submission of either ring: each ring's fence numbers rise, so the later of the two is the device's newest. */
    const uint32_t last0=ring(0)->lastSubmitted(),last1=preemption()?ring(1)->lastSubmitted():0;
    const uint32_t last=(int32_t)(last1-last0)>0?last1:last0;
    if(!last)return kIOReturnSuccess;
    /* A job on the second ring that the CP cannot reach: the ring was given up (dead), or it has waited so long that the switch is
     * not coming. The first ring's progress hides this from the check below, so it is judged on its own. */
    if(preemption()) {
        const uint64_t now=clock_now_?clock_now_(clock_cookie_):0;
        /* A busy high ring starves the low one by design (driveSwitch lets it through after PreemptAgingUs); only a low-ring job that waits
         * with the high ring idle and no switch in flight is a CP that cannot be reached. */
        const bool reachable=!preempt_.inFlight() && !pendingOn(0);
        for(auto &job:jobs_)if(job.active && job.ring==1 && job.ring!=preempt_.loaded()) {
            const bool aged=reachable && now && job.submit_us && now-job.submit_us>PreemptStrandedUs;
            if(preempt_dead_ || aged) {
                markPreemptDead(preempt_dead_?dead_reason_:3);
                stranded_=true;*hung=true;++stats_.hangs;
                return kIOReturnSuccess;
            }
        }
    }
    NativeAdrenoRing *const r=ringOfFence(last)?ringOfFence(last):ring(0);
    uint32_t fence=0;
    if(r->observeFence(last,nullptr,0,&fence)==NativeAdrenoRingFencePoisoned)return poison();
    if(fence!=hang_fence_) {hang_fence_=fence;progress_retries_=0;return kIOReturnSuccess;}
    if(fence>=last || madeProgress())return kIOReturnSuccess;
    progress_retries_=0;++stats_.hangs;*hung=true;
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoSubmit::recover(NativeAdrenoRestart restart,void *cookie,const NativeAdrenoRingClock *clock,
    NativeAdrenoRecovery *out)
{
    if(!out)return kIOReturnBadArgument;*out={};
    if(!attached_)return kIOReturnNotReady;
    if(!restart)return kIOReturnUnsupported;
    /* The newest fence of either ring and what the CP last wrote on the ring the restart left it on (the first ring). */
    const uint32_t last0=ring(0)->lastSubmitted(),last1=preemption()?ring(1)->lastSubmitted():0;
    const uint32_t last=(int32_t)(last1-last0)>0?last1:last0;
    uint32_t fence=0;
    const bool stranded=stranded_;
    stranded_=false;last_stranded_=stranded;
    if(stranded) {
        /* No job is to blame: the second ring's work never got a CP. What each ring finished retires by that ring's own fence, and the
         * replay starts below the oldest job left, whichever ring it sat on. */
        for(auto &job:jobs_)if(job.active) {
            uint32_t done=0;
            NativeAdrenoRing *const r=ringOfFence(job.fence)?ringOfFence(job.fence):ring(0);
            if(!r->fenceValue(&done) && (int32_t)(done-job.fence)>=0) {
                IOReturn status=release(job);if(status)return status;
                ++stats_.completed;
            }
        }
        bool any=false;uint32_t oldest=last;
        for(auto &job:jobs_)if(job.active && (!any || (int32_t)(job.fence-oldest)<0)) {oldest=job.fence;any=true;}
        fence=any?oldest-1:last;
        ++rescues_;
        native_adreno_recover_trace[2]=fence;native_adreno_recover_trace[3]=last;
    } else if(preemption()) {
        /* Two rings: a job is done when its own ring's fence says so (ring 0's fence alone knows nothing of what ring 1 finished, and
         * would name a finished job as the hung one). The oldest job left is the one the CP was running, the others wait behind it. */
        bool any=false;uint32_t oldest=last;
        for(auto &job:jobs_)if(job.active) {
            uint32_t done=0;
            NativeAdrenoRing *const r=ringOfFence(job.fence)?ringOfFence(job.fence):ring(0);
            if(!r->fenceValue(&done) && (int32_t)(done-job.fence)>=0) {
                IOReturn status=release(job);if(status)return status;
                ++stats_.completed;
            } else if(!any || (int32_t)(job.fence-oldest)<0) {oldest=job.fence;any=true;}
        }
        fence=any?oldest-1:last;
        native_adreno_recover_trace[2]=fence;native_adreno_recover_trace[3]=last;
    } else {
        const IOReturn fr=ring(0)->fenceValue(&fence);
        native_adreno_recover_trace[2]=fence;native_adreno_recover_trace[3]=last;
        if(fr || fence>last) {native_adreno_recover_trace[0]=1;native_adreno_recover_trace[1]=uint32_t(fr);return poison();}
        /* What already completed retires as usual. */
        for(auto &job:jobs_)if(job.active && job.fence<=fence) {
            IOReturn status=release(job);if(status)return status;
            ++stats_.completed;
        }
    }
    const uint32_t hung=fence<last?fence+1:fence;
    Job *guilty=(!stranded && fence<last)?find(hung):nullptr;
    out->fence=hung;
    if(guilty) {
        NativeAdrenoVm *vm=guilty->vm?guilty->vm:vm_;
        vm->noteHang(vm!=vm_);out->guilty=vm;
    }
    /* A hang inside a second-ring job is blamed on the second ring: it is given up (reason 4), the replay and everything after run on the first. */
    if(guilty && guilty->ring==1)markPreemptDead(4);
    recovery_info_[0]=guilty?uint32_t(guilty->ring):9;recovery_info_[1]=last0;recovery_info_[2]=last1;recovery_info_[3]=preemption()?preempt_.loaded():0;
    // A stranded queue has no guilty job: its first pending job must execute.
    // Only a job identified as guilty is skipped by advancing past its fence.
    const uint32_t restart_fence=guilty?hung:fence;
    IOReturn status=restart(cookie,ring(0),restart_fence);
    out->status=status;
    if(status) {native_adreno_recover_trace[0]=2;native_adreno_recover_trace[1]=uint32_t(status);return poison();}
    poisoned_=false;hang_fence_=restart_fence;progress_retries_=0;
    if(guilty) {status=release(*guilty);if(status)return status;}
    /* The GPU is idle after the restart's CP init: the CPU installs the kernel table, and each replayed job switches to its own. */
    if(table_mode_) {
        if(!write_table_) {native_adreno_recover_trace[0]=3;native_adreno_recover_trace[1]=0;return poison();}
        status=write_table_(table_cookie_,vm_->ttbr0());
        if(status) {native_adreno_recover_trace[0]=3;native_adreno_recover_trace[1]=uint32_t(status);return poison();}
        if(table_mode_==2)ring(0)->tableInstalled(vm_->ttbr0());
        table_vm_=vm_;
    }
    /* The restart's CP init ran on the first ring: it is the one the CP runs and every replayed job goes there, whatever ring it
     * came from (the words are ring-agnostic and their fence numbers are kept, so each waiter still finds its value). */
    if(preemption()) {
        preempt_.restart(0);low_service_us_=low_slice_until_=0;aging_grant_=false;
        ring(0)->setCurrent(true);
        (void)ring(1)->restartSecondary(restart_fence);
        ring(1)->setCurrent(false);
        for(unsigned i=0;i<ring_count_;++i) {
            ring(i)->tableInstalled(vm_->ttbr0());
            if(ring(i)->resetExecutedTable(vm_->ttbr0()))return poison();
        }
    }
    uint32_t nop=0;
    if(AdrenoPM4Type7(0x10,0,&nop)!=AdrenoPM4Success) {native_adreno_recover_trace[0]=4;return poison();}   /* CP_NOP */
    for(uint32_t next=restart_fence+1;next && next<=last;++next) {
        Job *job=find(next);
        NativeAdrenoVm *vm=job && job->vm?job->vm:vm_;
        const bool run=job && !vm->unusable() && job->word_count;
        status=useVm(vm,clock);
        if(status) {native_adreno_recover_trace[0]=5;native_adreno_recover_trace[1]=uint32_t(status);return poison();}
        ring(0)->useContext(job?job->context:0);
        uint32_t value=0;
        status=preemption()?ring(0)->submitFramed(run?job->words:&nop,run?job->word_count:1,next,&value):
            ring(0)->submitFramed(run?job->words:&nop,run?job->word_count:1,&value);
        if(status==kIOReturnNoResources && !value && ring(0)->lastSubmitted()>restart_fence) {
            // Replay can contain both rings' queues and exceed one ring's
            // capacity. Drain the work already replayed, then reuse its space.
            const NativeAdrenoRingFence drained=ring(0)->wait(ring(0)->lastSubmitted(),clock,2000000,nullptr);
            if(drained==NativeAdrenoRingFenceComplete)
                status=preemption()?ring(0)->submitFramed(run?job->words:&nop,run?job->word_count:1,next,&value):
                    ring(0)->submitFramed(run?job->words:&nop,run?job->word_count:1,&value);
            else status=drained==NativeAdrenoRingFenceTimeout?kIOReturnTimeout:kIOReturnIOError;
        }
        if(status || value!=next) {native_adreno_recover_trace[0]=6;native_adreno_recover_trace[1]=status?uint32_t(status):value;return poison();}
        if(job) {
            if(job->replays<255)++job->replays;
            job->replay_us=clock && clock->now_us?clock->now_us(clock->cookie):0;
        }
        if(job && preemption()) {job->ring=0;noteFence(next,0);}
        ++out->replayed;
    }
    ++stats_.restarts;
    return kIOReturnSuccess;
}

void NativeAdrenoSubmit::markPreemptDead(uint32_t reason) {
    if(!preempt_dead_) {preempt_dead_=true;dead_reason_=reason;}
}

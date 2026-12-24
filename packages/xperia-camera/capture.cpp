// SPDX-License-Identifier: MIT
// The only streaming path. The application owns the CameraManager, requests
// and DMA buffers. One completed request remains held until the next read.
#include <libcamera/libcamera.h>
#include <array>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <vector>
#include <cerrno>
using namespace libcamera;
namespace {
struct Capture {
    CameraManager manager;
    std::shared_ptr<Camera> cam;
    std::unique_ptr<CameraConfiguration> config;
    std::unique_ptr<FrameBufferAllocator> alloc;
    Stream *stream = nullptr;
    std::vector<std::unique_ptr<Request>> requests;
    std::mutex mutex;
    std::condition_variable cv;
    std::array<Request *, 16> ring{};
    unsigned head = 0, count = 0;
    Request *held = nullptr;
    bool started = false, acquired = false, managerStarted = false;
    int fault = 0;

    void complete(Request *r) {
        if (r->status() == Request::RequestCancelled) return;
        std::lock_guard<std::mutex> lock(mutex);
        if (count == ring.size()) fault = -EOVERFLOW;
        else ring[(head + count++) % ring.size()] = r;
        cv.notify_one();
    }

    int open(const char *model, unsigned w, unsigned h, unsigned bayer, unsigned buffers) {
        const PixelFormat formats10[] = {formats::SBGGR10_CSI2P, formats::SGBRG10_CSI2P,
                                         formats::SGRBG10_CSI2P, formats::SRGGB10_CSI2P};
        if (bayer >= 4 || buffers < 4 || buffers > ring.size()) return -EINVAL;
        int rc = manager.start();
        if (rc < 0) return rc;
        managerStarted = true;
        for (auto &candidate : manager.cameras()) {
            const auto name = candidate->properties().get(properties::Model);
            if (name && *name == model) {
                if (cam) return -ENOTUNIQ;
                cam = candidate;
            }
        }
        if (!cam) return -ENODEV;
        if ((rc = cam->acquire()) < 0) return rc;
        acquired = true;
        config = cam->generateConfiguration({StreamRole::Raw});
        if (!config || config->size() != 1) return -ENOTSUP;
        auto &cfg = config->at(0);
        cfg.size = {w, h};
        cfg.pixelFormat = formats10[bayer];
        cfg.bufferCount = buffers;
        if (config->validate() == CameraConfiguration::Invalid) return -EINVAL;
        if ((rc = cam->configure(config.get())) < 0) return rc;
        std::fprintf(stderr,"Xperia RAW %s %s stride=%u buffers=%u\n",
                     model,cfg.toString().c_str(),cfg.stride,cfg.bufferCount);
        if (cfg.size != Size(w,h) || cfg.pixelFormat != formats10[bayer] ||
            cfg.stride < w * 5 / 4) return -EPROTO;
        stream = cfg.stream();
        alloc = std::make_unique<FrameBufferAllocator>(cam);
        if ((rc = alloc->allocate(stream)) < 0) return rc;
        const auto &pool = alloc->buffers(stream);
        if (pool.size() < 3 || pool.size() > ring.size()) return -ENOBUFS;
        for (const auto &buf : pool) {
            const auto &planes = buf->planes();
            if (planes.size() != 1 || planes[0].offset != 0 ||
                planes[0].length < uint64_t(cfg.stride)*h) return -EMSGSIZE;
            auto req = cam->createRequest(requests.size());
            if (!req) return -ENOMEM;
            if ((rc=req->addBuffer(stream,buf.get())) < 0) return rc;
            requests.push_back(std::move(req));
        }
        cam->requestCompleted.connect(this, &Capture::complete);
        return 0;
    }

    int start() {
        if (started) return -EALREADY;
        int rc = cam->start();
        if (rc < 0) return rc;
        started = true;
        for (auto &r : requests) {
            if (r->status()!=Request::RequestPending) r->reuse(Request::ReuseBuffers);
            if ((rc=cam->queueRequest(r.get())) < 0) return rc;
        }
        return 0;
    }
    int stop() {
        if (!started) return 0;
        int rc=cam->stop();
        if (rc<0) return rc;
        started=false;
        std::lock_guard<std::mutex> lock(mutex);
        head=count=0; held=nullptr; fault=0;
        return 0;
    }
    int next(bool latest, unsigned &seq) {
        if (!started) return -EPIPE;
        if (held) {
            held->reuse(Request::ReuseBuffers);
            int rc=cam->queueRequest(held);
            held=nullptr;
            if (rc<0) return rc;
        }
        std::unique_lock<std::mutex> lock(mutex);
        if (!cv.wait_for(lock, std::chrono::milliseconds(latest ? 450 : 1100),
                         [this]{return count || fault;})) return -ETIMEDOUT;
        if (fault) return fault;
        // Drain only the backlog seen at entry, never the next incoming frame.
        unsigned n=latest ? count : 1;
        while (n--) {
            held=ring[head];
            head=(head+1)%ring.size();
            --count;
            if (!n) break;
            lock.unlock();
            held->reuse(Request::ReuseBuffers);
            int rc=cam->queueRequest(held);
            held=nullptr;
            if (rc<0) return rc;
            lock.lock();
        }
        auto *frame=held->findBuffer(stream);
        if (!frame || frame->metadata().status != FrameMetadata::FrameSuccess ||
            frame->metadata().planes().size()!=1 ||
            frame->metadata().planes()[0].bytesused < config->at(0).stride * config->at(0).size.height)
            return -EIO;
        seq=frame->metadata().sequence;
        return int(held->cookie());
    }
    ~Capture() {
        const auto t = std::chrono::steady_clock::now();
        stop();
        if (cam) cam->requestCompleted.disconnect(this);
        requests.clear(); alloc.reset(); config.reset();
        if (acquired) cam->release();
        cam.reset();
        if (managerStarted) manager.stop();
        using namespace std::chrono;
        auto ms=duration_cast<milliseconds>(steady_clock::now()-t).count();
        if (ms>100) std::fprintf(stderr,"Xperia release %lld ms\n",static_cast<long long>(ms));
    }
};
}
extern "C" {
int xc_open(const char *model,unsigned width,unsigned height,unsigned bayer,
            unsigned buffers,Capture **out,unsigned *stride) noexcept {
    try {
        auto c=std::make_unique<Capture>();
        int rc=c->open(model,width,height,bayer,buffers);
        if (rc<0) { std::fprintf(stderr,"Xperia configure: %d\n",rc);return rc; }
        *stride=c->config->at(0).stride;
        *out=c.release();
        return int((*out)->requests.size());
    } catch (...) { return -EIO; }
}
void xc_close(Capture *c) noexcept { delete c; }
int xc_start(Capture *c) noexcept {try {return c->start();}catch (...) {return -EIO;}}
int xc_stop(Capture *c) noexcept {try {return c->stop();}catch (...) {return -EIO;}}
int xc_buffer(Capture *c,unsigned index,unsigned *len) noexcept {
    if (index>=c->requests.size()) return -EINVAL;
    const auto &plane=c->alloc->buffers(c->stream)[index]->planes()[0];
    *len=plane.length;
    return plane.fd.get();
}
int xc_frame(Capture *c,int latest,unsigned *seq) noexcept {
    try {return c->next(latest,*seq);}catch (...) {return -EIO;}
}
}

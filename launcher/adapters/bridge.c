/* R36S GL4ES -> Mali GBM -> DRM. Targets the XImage callback of the pinned
 * GL4ES build only. Not a system EGL implementation. */
#define _GNU_SOURCE
#include <stdint.h>
#include <errno.h>
#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <gbm.h>
#include <poll.h>
#include <xf86drm.h>
#include <xf86drmMode.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define W 640
#define H 480
#define SLOTS 8
static struct gbm_device *device;
static struct surface {
    EGLSurface egl;
    struct gbm_surface *gbm;
    int ready;
    int awaiting_swap, interval;
    long long last;
} surfaces[SLOTS];

/* DRM owns the display only while the port is active. Keep the scanned-out
 * BO and any queued BO locked until their page-flip event arrives. */
static int kms=-1;
static uint32_t connector,crtc;
static drmModeModeInfo mode;
static drmModeCrtc *previous;
static struct gbm_bo *front,*queued;
static int flipped;
static unsigned shown,skipped;
static struct gbm_surface *screen;

static void fail_kms(const char *what){
    fprintf(stderr,"mg07: display error %s (%s)\n",what,strerror(errno));
    _exit(73);
}
static void panel(void){
    drmModeRes *res=drmModeGetResources(kms);
    if(!res)fail_kms("resources");
    for(int i=0; i<res->count_connectors && !connector; i++){
        drmModeConnector *c=drmModeGetConnector(kms,res->connectors[i]);
        if(!c)continue;
        if(c->connection==DRM_MODE_CONNECTED && c->connector_type==DRM_MODE_CONNECTOR_DSI){
            for(int j=0;j<c->count_modes;j++)if(c->modes[j].hdisplay==W && c->modes[j].vdisplay==H){
                mode=c->modes[j];
                connector=c->connector_id;
                break;
            }
            if(connector){
                drmModeEncoder *e=c->encoder_id?drmModeGetEncoder(kms,c->encoder_id):NULL;
                if(e){crtc=e->crtc_id;drmModeFreeEncoder(e);}
                for(int j=0;!crtc && j<c->count_encoders;j++){
                    e=drmModeGetEncoder(kms,c->encoders[j]);
                    if(!e)continue;
                    for(int k=0;k<res->count_crtcs;k++)if(e->possible_crtcs&(1u<<k)){
                        crtc=res->crtcs[k];break;
                    }
                    drmModeFreeEncoder(e);
                }
            }
        }
        drmModeFreeConnector(c);
    }
    drmModeFreeResources(res);
    if(!connector||!crtc)fail_kms("no 640x480 DSI");
    previous=drmModeGetCrtc(kms,crtc);
    fprintf(stderr,"mg07: DSI %u crtc=%u mode=%s %dHz master=%d\n",connector,crtc,mode.name,mode.vrefresh,drmIsMaster(kms));
}
static void remove_fb(struct gbm_bo *bo,void *id) {
    (void)bo;
    drmModeRmFB(kms,(uint32_t)(uintptr_t)id);
}
static uint32_t scanout_id(struct gbm_bo *bo){
    uint32_t fb=(uint32_t)(uintptr_t)gbm_bo_get_user_data(bo);
    if(fb)return fb;
    uint32_t h=gbm_bo_get_handle(bo).u32;
    if(drmModeAddFB(kms,W,H,24,32,gbm_bo_get_stride(bo),h,&fb)){
        int dma=gbm_bo_get_fd(bo);
        if(dma<0||drmPrimeFDToHandle(kms,dma,&h))fail_kms("prime");
        close(dma);
        if(drmModeAddFB(kms,W,H,24,32,gbm_bo_get_stride(bo),h,&fb))fail_kms("framebuffer");
    }
    gbm_bo_set_user_data(bo,(void*)(uintptr_t)fb,remove_fb);
    return fb;
}
static void completed(int fd,unsigned seq,unsigned sec,unsigned us,void *p){
    (void)fd;(void)seq;(void)sec;(void)us;(void)p;
    flipped=1;
}
static int finish_flip(int wait){
    if(!queued)return 1;
    drmEventContext ctx={.version=2,.page_flip_handler=completed};
    while(!flipped){
        struct pollfd p={.fd=kms,.events=POLLIN};
        int n=poll(&p,1,wait?450:0);
        if(n<0 && errno==EINTR)continue;
        if(n==0 && !wait)return 0;
        if(n<=0||!(p.revents&POLLIN)||drmHandleEvent(kms,&ctx))fail_kms("flip timeout");
    }
    gbm_surface_release_buffer(screen,front);
    front=queued;
    queued=NULL;
    shown++;
    return 1;
}
static void put_frame(struct gbm_surface *g,struct gbm_bo *bo){
    uint32_t fb=scanout_id(bo);
    if(!front){
        if(drmModeSetCrtc(kms,crtc,fb,0,0,&connector,1,&mode))fail_kms("set DSI");
        screen=g;
        front=bo;
        shown++;
    }else{
        if(screen!=g)fail_kms("second display");
        flipped=0;
        if(drmModePageFlip(kms,crtc,fb,DRM_MODE_PAGE_FLIP_EVENT,NULL))fail_kms("page flip");
        queued=bo;
    }
}
static void close_screen(struct gbm_surface *g){
    if(screen!=g)return;
    finish_flip(1);
    if(previous && previous->mode_valid && previous->buffer_id)
        drmModeSetCrtc(kms,crtc,previous->buffer_id,previous->x,previous->y,&connector,1,&previous->mode);
    if(previous)drmModeFreeCrtc(previous);
    previous=NULL;
    if(front)gbm_surface_release_buffer(screen,front);
    front=NULL;screen=NULL;connector=0;crtc=0;
}

static void *driver(const char *name) {
    static void *lib;
    if (!lib) lib=dlopen("libMali.so", RTLD_NOW|RTLD_LOCAL);
    void *fn=lib?dlsym(lib,name):NULL;
    if(!fn){fprintf(stderr,"Mali driver missing %s\n",name);_exit(71);}
    return fn;
}
#define REAL(name) ((__typeof__(&name))driver(#name))

EGLDisplay eglGetDisplay(EGLNativeDisplayType unused) {
    (void)unused;
    if(!device) {
        int fd=open("/dev/dri/card0",O_RDWR|O_CLOEXEC);
        if(fd<0) return EGL_NO_DISPLAY;
        kms=fd;
        device=gbm_create_device(fd);
        if(!device){close(fd);return EGL_NO_DISPLAY;}
    }
    return REAL(eglGetDisplay)((EGLNativeDisplayType)device);
}

/* GL4ES requests X pixmap configs. Mali GBM has no X pixmaps. Include
 * pbuffer-only configs in the initial enumeration to keep IDs consistent. */
EGLBoolean eglChooseConfig(EGLDisplay d,const EGLint *in,EGLConfig *cfg,EGLint cap,EGLint *count) {
    EGLint a[128];
    unsigned n=0,found=0;
    if(in) for(;in[n]!=EGL_NONE;n+=2){
        if(n>=124) return EGL_FALSE;
        a[n]=in[n];
        a[n+1]=in[n+1];
        if(in[n]==EGL_SURFACE_TYPE){a[n+1]=EGL_PBUFFER_BIT|EGL_WINDOW_BIT;found=1;}
    }
    if(!found){a[n++]=EGL_SURFACE_TYPE;a[n++]=EGL_DONT_CARE;}
    a[n]=EGL_NONE;
    return REAL(eglChooseConfig)(d,a,cfg,cap,count);
}

EGLSurface eglCreatePbufferSurface(EGLDisplay d,EGLConfig cfg,const EGLint *a) {
    int width=0,height=0;
    if(a) for(int j=0;a[j]!=EGL_NONE;j+=2){
        if(a[j]==EGL_WIDTH)width=a[j+1];
        if(a[j]==EGL_HEIGHT)height=a[j+1];
    }
    if(width==W && height==H && device){
        EGLint format=0;
        REAL(eglGetConfigAttrib)(d,cfg,EGL_NATIVE_VISUAL_ID,&format);
        fprintf(stderr,"mg07: %dx%d format=%x\n",width,height,format);
        for(int i=0;i<SLOTS;i++){
            if(surfaces[i].gbm)continue;
            if(format!=GBM_FORMAT_ARGB8888 && format!=GBM_FORMAT_XRGB8888)break;
            struct gbm_surface *g=gbm_surface_create(device,W,H,format,
                                        GBM_BO_USE_SCANOUT|GBM_BO_USE_RENDERING);
            if(!g)break;
            EGLSurface s=REAL(eglCreateWindowSurface)(d,cfg,(EGLNativeWindowType)g,NULL);
            if(s!=EGL_NO_SURFACE){
                surfaces[i]=(struct surface){.egl=s,.gbm=g};
                return s;
            }
            gbm_surface_destroy(g);
            break;
        }
        fprintf(stderr,"mg07: falling back to pbuffer\n");
    }
    return REAL(eglCreatePbufferSurface)(d,cfg,a);
}

EGLBoolean eglDestroySurface(EGLDisplay d,EGLSurface s) {
    EGLBoolean ok=REAL(eglDestroySurface)(d,s);
    if(ok && s)for(int i=0;i<SLOTS;i++)if(surfaces[i].egl==s){
        struct surface *f=&surfaces[i];
        close_screen(f->gbm);
        gbm_surface_destroy(f->gbm);
        *f=(struct surface){0};
        break;
    }
    return ok;
}

static long long usec(void){
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (long long)t.tv_sec*1000000+t.tv_nsec/1000;
}

/* The input process atomically replaces a short text file when SELECT+X is
 * pressed. Read it at most ten times a second, outside the rendering state. */
static int limit=60;
static long long next_check,notice;
static unsigned submitted;
static void read_limit(struct surface *f,long long now){
    if(now<next_check)return;
    next_check=now+100000;
    const char *path=getenv("MG_LIMIT_FILE");
    int fps=60;
    if(path){
        char data[12]={0};
        int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
        if(fd>=0){
            ssize_t count=read(fd,data,sizeof(data)-1);
            close(fd);
            if(count>0){
                data[strcspn(data,"\r\n")]=0;
                if(!strcmp(data,"30"))fps=30;
                if(!strcmp(data,"0"))fps=0;
            }
        }
    }
    if(fps!=limit || !submitted){
        limit=fps;
        f->interval=limit==30?33333:0;
        f->last=0;
        notice=now+1800000;
        fprintf(stderr,"mg07: mode=%d\n",limit);
    }
}

/* A brief, noninteractive label in the top right. No X11 overlay or cursor.
 * The caller has disabled the scissor test and bound the screen for drawing. */
static void announce(void){
    static const char alphabet[]="036FPSUNLIM ";
    static const uint8_t glyphs[][7]={
        {14,17,19,21,25,17,14},{30,1,1,14,1,1,30},{14,16,16,30,17,17,14},
        {31,16,16,30,16,16,16},{30,17,17,30,16,16,16},{15,16,16,14,1,1,30},
        {17,17,17,17,17,17,14},{17,25,25,21,19,19,17},{16,16,16,16,16,16,31},
        {14,4,4,4,4,4,14},{17,27,21,21,17,17,17},{0,0,0,0,0,0,0}
    };
    const char *msg=limit==60?"60 FPS":limit==30?"30 FPS":"UNLIM";
    static const GLfloat dark[4]={.075f,.10f,.12f,1.f}, light[4]={.96f,.95f,.91f,1.f};
    GLint saved[4]; GLboolean mask[4];
    REAL(glGetIntegerv)(GL_SCISSOR_BOX,saved);
    REAL(glGetBooleanv)(GL_COLOR_WRITEMASK,mask);
    REAL(glColorMask)(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);
    REAL(glEnable)(GL_SCISSOR_TEST);
    const int n=(int)strlen(msg), left=W-18-n*12;
    void (*box)(GLint,GLint,GLsizei,GLsizei)=REAL(glScissor);
    void (*paint)(GLenum,GLint,const GLfloat*)=REAL(glClearBufferfv);
    box(left-4,H-30,W-10-(left-4),24);
    paint(GL_COLOR,0,dark);
    for(int i=0;i<n;i++){
        const char *c=strchr(alphabet,msg[i]);
        for(int j=0;j<7;j++){
            uint8_t bits=glyphs[c-alphabet][j];
            int k=0;
            while(k<5){
                if(!(bits&(16>>k))){k++;continue;}
                int first=k++;
                while(k<5 && (bits&(16>>k)))k++;
                box(left+2+i*12+first*2,H-13-j*2,(k-first)*2,2);
                paint(GL_COLOR,0,light);
            }
        }
    }
    box(saved[0],saved[1],saved[2],saved[3]);
    REAL(glColorMask)(mask[0],mask[1],mask[2],mask[3]);
    REAL(glDisable)(GL_SCISSOR_TEST);
}

/* During the first menu animation the game moves the X pointer but does
 * not paint its own cursor yet. Sample the unmodified READ framebuffer.
 * All drawing goes to the new screen buffer after the full-screen blit. */
enum intro_phase { INTRO_WAIT, INTRO_SHOW, INTRO_DONE };
static struct {
    enum intro_phase phase;
    long long next_menu, next_cursor, started;
    Display *display;
    unsigned misses;
} intro;

static void stop_intro(const char *why, long long now){
    if(intro.display)XCloseDisplay(intro.display);
    intro.display=NULL;
    intro.phase=INTRO_DONE;
    fprintf(stderr,"mg07: intro cursor %s after %lld ms\n",why,(now-intro.started)/1000);
}

/* Skip atypical pack state instead of changing the application's memory
 * layout or writing into a pixel buffer object. Rows are 8-byte aligned. */
static int read_patch(int x,int y,int w,int h,uint8_t *data){
    GLint pbo,row,skip_x,skip_y;
    REAL(glGetIntegerv)(GL_PIXEL_PACK_BUFFER_BINDING,&pbo);
    REAL(glGetIntegerv)(GL_PACK_ROW_LENGTH,&row);
    REAL(glGetIntegerv)(GL_PACK_SKIP_ROWS,&skip_y);
    REAL(glGetIntegerv)(GL_PACK_SKIP_PIXELS,&skip_x);
    if(pbo||row||skip_x||skip_y)return 0;
    REAL(glReadPixels)(x,y,w,h,GL_RGBA,GL_UNSIGNED_BYTE,data);
    return 1;
}

/* The supported 640x480 menu has warm sky on both sides of a dark tower.
 * Relative brightness works while fading in. The samples avoid the text. */
static int is_menu(const uint8_t *row){
    int sky=0;
    static const int points[]={30,85,215,308,550,600};
    for(unsigned i=0;i<sizeof(points)/sizeof(points[0]);i++){
        const uint8_t *p=row+4*points[i];
        if(p[0]>=12 && p[0]>p[1] && p[1]>p[2] && 4*p[2]<3*p[0])sky++;
    }
    int left=row[4*30]+row[4*85], right=row[4*550]+row[4*600];
    int tower=row[4*420]+row[4*435]+row[4*450];
    return sky>=5 && left>right && right*2>left && 3*tower<left+right;
}

/* A white pointer has a bright core against a dark edge. Search around
 * the actual location to allow for Wine's input queue during motion. */
static int game_cursor(int x,int y){
    enum { CW=48, CH=44 };
    uint8_t pixels[CH][CW][4]={0};
    int left=x-CW/2, bottom=H-1-y-CH/2;
    if(left<0)left=0;
    if(left>W-CW)left=W-CW;
    if(bottom<0)bottom=0;
    if(bottom>H-CH)bottom=H-CH;
    if(!read_patch(left,bottom,CW,CH,&pixels[0][0][0]))return 0;
    for(int j=1;j<CH-1;j++){
        int run=0;
        for(int i=0;i<CW;i++){
            const uint8_t *p=pixels[j][i];
            if(p[0]>220 && p[1]>220 && p[2]>220){
                run++;
                if(run>=4 && (pixels[j-1][i][0]<125 || pixels[j+1][i][0]<125))return 1;
            }else run=0;
        }
    }
    return 0;
}

static void crosshair(int x,int y){
    const GLfloat ink[4]={.12f,.11f,.10f,1.f},white[4]={1.f,1.f,1.f,1.f};
    GLint box[4];
    GLboolean mask[4];
    REAL(glGetIntegerv)(GL_SCISSOR_BOX,box);
    REAL(glGetBooleanv)(GL_COLOR_WRITEMASK,mask);
    REAL(glColorMask)(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);
    REAL(glEnable)(GL_SCISSOR_TEST);
    y=H-1-y;
    REAL(glScissor)(x-6,y-1,12,4);REAL(glClearBufferfv)(GL_COLOR,0,ink);
    REAL(glScissor)(x-2,y-5,4,12);REAL(glClearBufferfv)(GL_COLOR,0,ink);
    REAL(glScissor)(x-5,y,10,2);REAL(glClearBufferfv)(GL_COLOR,0,white);
    REAL(glScissor)(x-1,y-4,2,10);REAL(glClearBufferfv)(GL_COLOR,0,white);
    REAL(glScissor)(box[0],box[1],box[2],box[3]);
    REAL(glColorMask)(mask[0],mask[1],mask[2],mask[3]);
    REAL(glDisable)(GL_SCISSOR_TEST);
}

static void intro_cursor(long long now){
    if(now>=intro.next_menu){
        uint8_t row[W*4]={0};
        intro.next_menu=now+(intro.phase==INTRO_WAIT?50000:100000);
        if(!read_patch(0,H-1-190,W,1,row) || !is_menu(row)){
            if(intro.phase==INTRO_WAIT)return;
            if(++intro.misses>=2){stop_intro("left menu",now);return;}
        }else{
            intro.misses=0;
            if(intro.phase==INTRO_WAIT){
                intro.started=now;
                intro.display=XOpenDisplay(NULL);
                if(!intro.display){stop_intro("no pointer",now);return;}
                intro.phase=INTRO_SHOW;
                fprintf(stderr,"mg07: intro cursor menu detected\n");
            }
        }
    }
    if(intro.phase!=INTRO_SHOW)return;
    if(now-intro.started>22000000){stop_intro("timeout",now);return;}
    Window root,child;
    int x,y,wx,wy;
    unsigned buttons;
    if(!XQueryPointer(intro.display,DefaultRootWindow(intro.display),&root,&child,
                      &x,&y,&wx,&wy,&buttons) || x<0 || y<0 || x>=W || y>=H)return;
    if(now>=intro.next_cursor){
        intro.next_cursor=now+30000;
        if(game_cursor(x,y)){stop_intro("native visible",now);return;}
    }
    crosshair(x,y);
}

static void report(long long now){
    static unsigned old_shown,old_submit,old_skip;
    static long long start;
    static int old_mode=-1;
    if(old_mode==limit && now-start<2000000)return;
    if(old_mode==limit){
        double scale=1000000.0/(now-start);
        fprintf(stderr,"mg07: mode=%d render=%.2f display=%.2f skipped=%u shown=%u dt_us=%lld\n",
                limit,(submitted-old_submit)*scale,(shown-old_shown)*scale,
                skipped-old_skip,shown-old_shown,now-start);
    }
    old_mode=limit;start=now;
    old_shown=shown;old_submit=submitted;old_skip=skipped;
}

static void pace(struct surface *f){
    if(!f->interval)return;
    long long now=usec();
    long long due=f->last+f->interval;
    if(now<due){
        struct timespec when={.tv_sec=due/1000000,.tv_nsec=1000*(due%1000000)};
        while(clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&when,NULL)==EINTR){}
        now=usec();
    }
    /* No catch-up burst after a slow frame. */
    f->last=now;
}

EGLBoolean eglCopyBuffers(EGLDisplay d,EGLSurface s,EGLNativePixmapType target) {

    struct surface *f=NULL;
    for(int i=0;i<SLOTS;i++) if(s && surfaces[i].egl==s){ f=&surfaces[i];break;}
    if(!f || !target)return EGL_FALSE;
    const XImage *img=(const XImage*)target;
    if(img->width!=W || img->height!=H || img->bits_per_pixel!=32)return EGL_FALSE;
    if(!f->ready){
        if(!connector)panel();
        REAL(eglSwapInterval)(d,0);
        f->interval=limit==30?33333:0;
        f->ready=1;
    }
    /* GL4ES emulates separate read and draw framebuffer bindings. The game's
     * image is in its logical READ framebuffer. Save and restore Mali state. */
    static void (*get_binding)(GLenum, GLint *);
    if(!get_binding){
        const char *path=getenv("BOX64_LIBGL");
        void *gl=path?dlopen(path,RTLD_NOW|RTLD_LOCAL):NULL;
        if(!gl)return EGL_FALSE;
        get_binding=dlsym(gl,"glGetIntegerv");
        if(!get_binding)return EGL_FALSE;
    }
    GLint logical=0,read=0,draw=0;
    get_binding(GL_READ_FRAMEBUFFER_BINDING,&logical);
    /* This build of GL4ES presents inside glBlitFramebuffer, then Wine calls
     * SwapBuffers again with framebuffer 0. Consume only the paired repeat. */
    if(!logical && f->awaiting_swap){
        f->awaiting_swap=0;
        return EGL_TRUE;
    }
    f->awaiting_swap=0;
    long long now=usec();
    read_limit(f,now);
    if(logical && REAL(glIsFramebuffer)(logical)){
        REAL(glGetIntegerv)(GL_READ_FRAMEBUFFER_BINDING,&read);
        REAL(glGetIntegerv)(GL_DRAW_FRAMEBUFFER_BINDING,&draw);
        GLboolean scissor=REAL(glIsEnabled)(GL_SCISSOR_TEST);
        if(scissor) REAL(glDisable)(GL_SCISSOR_TEST);
        REAL(glBindFramebuffer)(GL_READ_FRAMEBUFFER,logical);
        REAL(glBindFramebuffer)(GL_DRAW_FRAMEBUFFER,0);
        REAL(glBlitFramebuffer)(0,0,W,H,0,0,W,H,GL_COLOR_BUFFER_BIT,GL_NEAREST);
        if(intro.phase!=INTRO_DONE)intro_cursor(now);
        if(now<notice)announce();
        REAL(glBindFramebuffer)(GL_READ_FRAMEBUFFER,read);
        REAL(glBindFramebuffer)(GL_DRAW_FRAMEBUFFER,draw);
        if(scissor) REAL(glEnable)(GL_SCISSOR_TEST);
        f->awaiting_swap=1;
    }
    submitted++;
    report(now);
    if(!finish_flip(limit!=0)){
        skipped++;
        REAL(glFlush)();
        return EGL_TRUE;
    }
    if(!REAL(eglSwapBuffers)(d,s))return EGL_FALSE;
    struct gbm_bo *bo=gbm_surface_lock_front_buffer(f->gbm);
    if(!bo)return EGL_FALSE;
    put_frame(f->gbm,bo);
    pace(f);
    if(shown==1 && !queued)fprintf(stderr,"mg07: KMS direct active\n");
    return EGL_TRUE;
}
__eglMustCastToProperFunctionPointerType eglGetProcAddress(const char *name) {
#define MATCH(x) if(!strcmp(name,#x))return (__eglMustCastToProperFunctionPointerType)x
    MATCH(eglGetDisplay); MATCH(eglChooseConfig); MATCH(eglCreatePbufferSurface);
    MATCH(eglCopyBuffers); MATCH(eglDestroySurface);
    return REAL(eglGetProcAddress)(name);
}

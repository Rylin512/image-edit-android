/* Provide WebView_AndroidGetJNIEnv for pyjnius on p4a's qt bootstrap. */
#include <dlfcn.h>
#include <stddef.h>
#include <android/log.h>

typedef struct JavaVM_ JavaVM;
typedef struct JNIEnv_ JNIEnv;

typedef JavaVM *(*GetJavaVMFn)(void);
typedef int (*GetEnvFn)(JavaVM *, void **, int);
typedef int (*AttachFn)(JavaVM *, void **, void *);

#define JNI_VERSION_1_6 0x00010006
#define LOG(...) __android_log_print(ANDROID_LOG_INFO, "jnienv_shim", __VA_ARGS__)

static const char *VM_SYMBOLS[] = {
    "_ZN16QtAndroidPrivate6javaVMEv",
    "_ZN15QJniEnvironment6javaVMEv",
};
static const char *QT_LIBS[] = {
    "libQt6Core_arm64-v8a.so",
    "libQt6Core.so.6",
    "libQt6Core.so",
};

static GetJavaVMFn resolve_get_vm(void)
{
    for (int i = 0; i < 2; i++) {
        void *fn = dlsym(RTLD_DEFAULT, VM_SYMBOLS[i]);
        if (fn) {
            LOG("resolved %s in global scope", VM_SYMBOLS[i]);
            return (GetJavaVMFn)fn;
        }
    }
    for (int i = 0; i < 3; i++) {
        void *handle = dlopen(QT_LIBS[i], RTLD_NOW | RTLD_GLOBAL);
        if (!handle) {
            LOG("dlopen %s failed: %s", QT_LIBS[i], dlerror());
            continue;
        }
        for (int j = 0; j < 2; j++) {
            void *fn = dlsym(handle, VM_SYMBOLS[j]);
            if (fn) {
                LOG("resolved %s in %s", VM_SYMBOLS[j], QT_LIBS[i]);
                return (GetJavaVMFn)fn;
            }
        }
    }
    LOG("could not resolve Qt javaVM()");
    return NULL;
}

__attribute__((visibility("default")))
JNIEnv *WebView_AndroidGetJNIEnv(void)
{
    static JavaVM *cached_vm = NULL;
    static int looked_up = 0;

    if (!looked_up) {
        looked_up = 1;
        GetJavaVMFn get_vm = resolve_get_vm();
        if (get_vm) {
            cached_vm = get_vm();
            LOG("javaVM=%p", (void *)cached_vm);
        }
    }
    if (!cached_vm)
        return NULL;

    void **fn = *(void ***)cached_vm;
    GetEnvFn get_env = (GetEnvFn)fn[6];
    AttachFn attach = (AttachFn)fn[4];

    void *env = NULL;
    int rc = get_env(cached_vm, &env, JNI_VERSION_1_6);
    LOG("GetEnv rc=%d env=%p", rc, env);
    if (rc != 0) {
        rc = attach(cached_vm, &env, NULL);
        LOG("AttachCurrentThread rc=%d env=%p", rc, env);
        if (rc != 0)
            return NULL;
    }
    return (JNIEnv *)env;
}


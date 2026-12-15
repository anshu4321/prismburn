// One connection per process. Only IOKit optical authoring devices qualify.
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOCFPlugIn.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/scsi/SCSITaskLib.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

static IOCFPlugInInterface **plugin;
static MMCDeviceInterface **mmc;
static SCSITaskDeviceInterface **device;
static int exclusive;
static void *buffer;
#define LIMIT 65536

void hd_close(void) {
    if (exclusive) (*device)->ReleaseExclusiveAccess(device);
    if (device) (*device)->Release(device);
    if (mmc) (*mmc)->Release(mmc);
    if (plugin) IODestroyPlugInInterface(plugin);
    free(buffer);
    buffer = NULL; device = NULL; mmc = NULL; plugin = NULL; exclusive = 0;
}

int hd_open(char *message, size_t length) {
    if (device) return -1;
    CFMutableDictionaryRef match = IOServiceMatching("IOService");
    CFMutableDictionaryRef props = CFDictionaryCreateMutable(NULL, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFDictionarySetValue(props, CFSTR(kIOPropertySCSITaskDeviceCategory),
                          CFSTR(kIOPropertySCSITaskAuthoringDevice));
    CFDictionarySetValue(match, CFSTR(kIOPropertyMatchKey), props);
    CFRelease(props);
    io_iterator_t it = IO_OBJECT_NULL;
    kern_return_t kr = IOServiceGetMatchingServices(kIOMainPortDefault, match, &it);
    if (kr != KERN_SUCCESS) {
        snprintf(message,length,"IOKit enumeration failed (0x%x)",kr);
        return -1;
    }
    io_service_t service = IOIteratorNext(it);
    io_service_t more = IOIteratorNext(it);
    IOObjectRelease(it);
    if (!service || more) {
        if (more) IOObjectRelease(more);
        if (service) IOObjectRelease(service);
        snprintf(message,length,"%s",service ? "Connect only one optical writer" : "No optical writer detected");
        return -1;
    }
    // Keep the plug-in's user client alive until both derived interfaces are released.
    SInt32 score = 0;
    kr = IOCreatePlugInInterfaceForService(service, kIOMMCDeviceUserClientTypeID,
                                          kIOCFPlugInInterfaceID, &plugin, &score);
    IOObjectRelease(service);
    if (kr != KERN_SUCCESS || !plugin) {
        snprintf(message,length,"Could not open the optical authoring interface (0x%x)",kr);
        hd_close(); return -1;
    }
    HRESULT hr = (*plugin)->QueryInterface(plugin, CFUUIDGetUUIDBytes(kIOMMCDeviceInterfaceID),
                                            (LPVOID *)&mmc);
    if (hr != S_OK || !mmc) {
        snprintf(message,length,"Could not query the MMC device interface (0x%x)",(unsigned)hr);
        hd_close(); return -1;
    }
    device = (*mmc)->GetSCSITaskDeviceInterface(mmc);
    if (!device) {
        snprintf(message,length,"Writer does not expose the MMC task interface");
        hd_close(); return -1;
    }
    kr = (*device)->ObtainExclusiveAccess(device);
    if (kr != kIOReturnSuccess) {
        snprintf(message,length,"Drive busy (0x%x). Close disc apps and dismiss Finder's blank disc prompt.", kr);
        hd_close(); return -1;
    }
    exclusive = 1;
    if (posix_memalign(&buffer, 16384, LIMIT)) {
        snprintf(message,length,"Cannot allocate transfer buffer");
        hd_close(); return -1;
    }
    return 0;
}

// Return actual transfer length, or -1 on transport/check condition.
// The caller receives the IOKit result, SCSI status and raw sense bytes.
int hd_send(UInt8 *cdb, int n, void *data, int bytes, int writing, UInt32 ms,
            UInt32 *result, UInt8 *status, UInt8 *sense) {
    if (!exclusive || bytes < 0 || bytes > LIMIT || (n!=6 && n!=10 && n!=12)) return -1;
    switch (cdb[0]) {
        case 0x00: case 0x12: case 0x1e: case 0x23: case 0x28: case 0x2a:
        case 0x35: case 0x46: case 0x51: case 0x52: case 0x5b: case 0xbb: break;
        default: return -1;
    }
    if (writing != (cdb[0] == 0x2a)) return -1;
    SCSITaskInterface **task = (*device)->CreateSCSITask(device);
    if (!task) return -1;
    SCSI_Sense_Data sd = {0};
    SCSITaskStatus st = kSCSITaskStatus_No_Status;
    UInt64 count = 0;
    SCSITaskSGElement el = {.address=(uintptr_t)buffer, .length=(UInt64)bytes};
    if (writing) memcpy(buffer, data, bytes);
    IOReturn rc = (*task)->SetCommandDescriptorBlock(task, cdb, n);
    if (!rc && bytes) rc = (*task)->SetScatterGatherEntries(task, &el, 1, bytes,
        writing ? kSCSIDataTransfer_FromInitiatorToTarget : kSCSIDataTransfer_FromTargetToInitiator);
    if (!rc) rc = (*task)->SetTimeoutDuration(task, ms);
    if (!rc) rc = (*task)->ExecuteTaskSync(task, &sd, &st, &count);
    (*task)->Release(task);
    *status = st; *result = rc;
    memcpy(sense, &sd, sizeof(sd) < 32 ? sizeof(sd) : 32);
    if (rc || st != kSCSITaskStatus_GOOD || count > (UInt64)bytes) return -1;
    if (count && !writing) memcpy(data, buffer, count);
    return (int)count;
}

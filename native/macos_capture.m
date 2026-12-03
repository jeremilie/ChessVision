#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#include <math.h>
#include <stdint.h>
#include <unistd.h>

typedef void (*CaptureDone)(uint64_t, const unsigned char *, size_t, size_t, const char *);

static NSMutableDictionary<NSString *, SCContentFilter *> *filters;

bool cv_screen_access(void) {
    return CGPreflightScreenCaptureAccess();
}

bool cv_request_screen_access(void) {
    return CGRequestScreenCaptureAccess();
}

bool cv_mouse_down(void) {
    return CGEventSourceButtonState(kCGEventSourceStateCombinedSessionState, kCGMouseButtonLeft);
}

uint32_t cv_window_number(void *handle) {
    if (!handle) return 0;
    NSView *view = (__bridge NSView *)handle;
    return view.window.windowNumber > 0 ? (uint32_t)view.window.windowNumber : 0;
}

void cv_present_overlay(void *handle) {
    NSWindow *window = ((__bridge NSView *)handle).window;
    if (!window) return;

    // The overlay belongs with the active board, even when Stage Manager
    // switches away from ChessVision's control panel.
    NSWindowCollectionBehavior previous = window.collectionBehavior;
    NSWindowCollectionBehavior behavior = previous;
    behavior &= ~(NSWindowCollectionBehaviorMoveToActiveSpace |
                  NSWindowCollectionBehaviorPrimary | NSWindowCollectionBehaviorAuxiliary |
                  NSWindowCollectionBehaviorFullScreenPrimary | NSWindowCollectionBehaviorFullScreenNone);
    behavior |= NSWindowCollectionBehaviorCanJoinAllApplications | NSWindowCollectionBehaviorCanJoinAllSpaces |
                NSWindowCollectionBehaviorFullScreenAuxiliary;
    if ([window isKindOfClass:NSPanel.class]) {
        if (!(window.styleMask & NSWindowStyleMaskNonactivatingPanel))
            window.styleMask |= NSWindowStyleMaskNonactivatingPanel;
        [(NSPanel *)window setFloatingPanel:YES];
    }
    window.hidesOnDeactivate = NO;
    if (window.level < NSPopUpMenuWindowLevel) window.level = NSPopUpMenuWindowLevel;
    if (behavior != previous) window.collectionBehavior = behavior;
    if (behavior != previous || !window.isVisible || !window.isOnActiveSpace ||
        !(window.occlusionState & NSWindowOcclusionStateVisible)) {
        [window orderFrontRegardless];
    }
}

static void deliver_image(CGImageRef image, uint64_t token, CaptureDone done) {
    size_t width = CGImageGetWidth(image), height = CGImageGetHeight(image);
    CGColorSpaceRef color = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef bitmap = CGBitmapContextCreate(NULL, width, height, 8, width * 4, color,
                                                kCGBitmapByteOrder32Little | kCGImageAlphaNoneSkipFirst);
    CGColorSpaceRelease(color);
    if (!bitmap) {
        done(token, NULL, 0, 0, "Screen bitmap could not be created");
        return;
    }
    CGContextDrawImage(bitmap, CGRectMake(0, 0, width, height), image);
    done(token, CGBitmapContextGetData(bitmap), width, height, NULL);
    CGContextRelease(bitmap);
}

static void capture_image(SCContentFilter *filter, CGDirectDisplayID display, NSString *key,
                          uint64_t token, CaptureDone done) {
    CGRect bounds = CGDisplayBounds(display);
    CGFloat ratio = MIN(1.0, 1720.0 / MAX(bounds.size.width, bounds.size.height));
    SCStreamConfiguration *config = [[SCStreamConfiguration alloc] init];
    config.width = (size_t)round(bounds.size.width * ratio);
    config.height = (size_t)round(bounds.size.height * ratio);
    config.showsCursor = NO;
    [SCScreenshotManager captureImageWithFilter:filter configuration:config
                            completionHandler:^(CGImageRef image, NSError *error) {
        @autoreleasepool {
            if (image) {
                deliver_image(image, token, done);
            } else {
                @synchronized([SCContentFilter class]) {
                    [filters removeObjectForKey:key];
                }
                done(token, NULL, 0, 0, error.localizedDescription.UTF8String ?: "Screen capture failed");
            }
        }
    }];
}

void cv_capture(double x, double y, uint32_t demo_window, uint64_t token, CaptureDone done) {
    @autoreleasepool {
        CGDirectDisplayID display = 0;
        uint32_t count = 0;
        if (CGGetDisplaysWithPoint(CGPointMake(x, y), 1, &display, &count) != kCGErrorSuccess || !count) {
            done(token, NULL, 0, 0, "Display is unavailable");
            return;
        }
        NSString *key = [NSString stringWithFormat:@"%u:%u", display, demo_window];
        SCContentFilter *cached;
        @synchronized([SCContentFilter class]) {
            if (!filters) filters = [NSMutableDictionary dictionary];
            cached = filters[key];
        }
        if (cached) {
            capture_image(cached, display, key, token, done);
            return;
        }

        [SCShareableContent getShareableContentExcludingDesktopWindows:NO onScreenWindowsOnly:NO
                                                   completionHandler:^(SCShareableContent *content, NSError *error) {
            @autoreleasepool {
                SCDisplay *screen = nil;
                for (SCDisplay *candidate in content.displays) {
                    if (candidate.displayID == display) {
                        screen = candidate;
                        break;
                    }
                }
                if (!screen) {
                    done(token, NULL, 0, 0, error.localizedDescription.UTF8String ?: "Display is unavailable");
                    return;
                }

                NSMutableArray<SCRunningApplication *> *excluded = [NSMutableArray array];
                BOOL excludesSelf = NO;
                for (SCRunningApplication *app in content.applications) {
                    if (app.processID == getpid()) excludesSelf = YES;
                    if (app.processID == getpid() || [app.bundleIdentifier isEqualToString:@"org.chessvision.desktop"]) {
                        [excluded addObject:app];
                    }
                }

                SCWindow *demo = nil;
                NSMutableArray<SCWindow *> *own_windows = [NSMutableArray array];
                for (SCWindow *window in content.windows) {
                    if (window.owningApplication.processID != getpid() &&
                        ![window.owningApplication.bundleIdentifier isEqualToString:@"org.chessvision.desktop"]) continue;
                    if (window.windowID == demo_window) demo = window;
                    else [own_windows addObject:window];
                }

                SCContentFilter *filter = excludesSelf
                    ? [[SCContentFilter alloc] initWithDisplay:screen excludingApplications:excluded
                                            exceptingWindows:demo ? @[demo] : @[]]
                    : [[SCContentFilter alloc] initWithDisplay:screen excludingWindows:own_windows];

                if (excludesSelf && (!demo_window || demo)) {
                    @synchronized([SCContentFilter class]) {
                        if (filters.count >= 12) [filters removeAllObjects];
                        filters[key] = filter;
                    }
                }
                capture_image(filter, display, key, token, done);
            }
        }];
    }
}

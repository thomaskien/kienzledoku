#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#import "KienzledokuMenus.h"
#include <stdio.h>
#include <string.h>

@interface KienzledokuWindowDelegate : NSObject
<NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate>
@property(nonatomic, strong) NSURL *startURL;
@property(nonatomic) BOOL protocolFocus;
@property(nonatomic, strong) NSString *iconPath;
@property(nonatomic, strong) NSWindow *window;
@property(nonatomic, strong) WKWebView *webView;
@end

@implementation KienzledokuWindowDelegate

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    (void)notification;
    NSScreen *screen = [NSScreen mainScreen];
    NSRect visible = screen != nil
        ? screen.visibleFrame
        : NSMakeRect(0, 0, 1280, 800);
    CGFloat minimumWidth = MIN(1100.0, visible.size.width);
    CGFloat width = MAX(minimumWidth, MIN(1440.0, floor(visible.size.width * 0.94)));
    CGFloat height = MIN(960.0, floor(visible.size.height * 0.94));
    NSRect frame = NSMakeRect(
        NSMidX(visible) - width / 2.0,
        NSMidY(visible) - height / 2.0,
        width,
        height);
    NSWindowStyleMask style =
        NSWindowStyleMaskTitled |
        NSWindowStyleMaskClosable |
        NSWindowStyleMaskMiniaturizable |
        NSWindowStyleMaskResizable;

    self.window = [[NSWindow alloc]
        initWithContentRect:frame
        styleMask:style
        backing:NSBackingStoreBuffered
        defer:NO];
    self.window.title = @"kienzledoku record 1.9.2";
    self.window.minSize = NSMakeSize(
        minimumWidth,
        MIN(700.0, visible.size.height));
    self.window.delegate = self;
    self.window.releasedWhenClosed = NO;
    KienzledokuInstallMenus(self.window, @"kienzledoku record");

    WKWebViewConfiguration *configuration = [[WKWebViewConfiguration alloc] init];
    configuration.websiteDataStore = [WKWebsiteDataStore nonPersistentDataStore];

    self.webView = [[WKWebView alloc]
        initWithFrame:self.window.contentView.bounds
        configuration:configuration];
    self.webView.autoresizingMask = NSViewWidthSizable | NSViewHeightSizable;
    self.webView.navigationDelegate = self;
    self.webView.UIDelegate = self;
    self.webView.customUserAgent = @"kienzledoku-record/1.9.2";
    [self.window.contentView addSubview:self.webView];

    if (self.iconPath.length > 0) {
        NSImage *icon = [[NSImage alloc] initWithContentsOfFile:self.iconPath];
        if (icon != nil) {
            NSApp.applicationIconImage = icon;
        }
    }

    if (self.protocolFocus) {
        self.window.collectionBehavior |= NSWindowCollectionBehaviorMoveToActiveSpace | NSWindowCollectionBehaviorFullScreenAuxiliary;
        self.window.initialFirstResponder = self.webView;
    }
    [self.webView loadRequest:[NSURLRequest requestWithURL:self.startURL]];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
}

// WebKit creates its content responder during the first navigation.
- (void)webView:(WKWebView *)webView didFinishNavigation:(WKNavigation *)navigation {
    if (!self.protocolFocus) return;
    self.protocolFocus = NO;
    if (@available(macOS 14.0, *)) [NSApp activate];
    else [NSApp activateIgnoringOtherApps:YES];
    [self.window orderFrontRegardless];
    [self.window makeKeyAndOrderFront:nil];
    [self.window makeFirstResponder:webView];
}

- (void)windowWillClose:(NSNotification *)notification {
    (void)notification;
    [NSApp terminate:nil];
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {
    (void)sender;
    return YES;
}

- (void)webViewDidClose:(WKWebView *)webView {
    (void)webView;
    [self.window close];
}

- (void)webView:(WKWebView *)webView
    runJavaScriptConfirmPanelWithMessage:(NSString *)message
    initiatedByFrame:(WKFrameInfo *)frame
    completionHandler:(void (^)(BOOL))completionHandler {
    (void)webView;
    (void)frame;
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"Aufnahme verwerfen?";
    alert.informativeText = message;
    alert.alertStyle = NSAlertStyleWarning;
    [alert addButtonWithTitle:@"Verwerfen und schließen"];
    [alert addButtonWithTitle:@"Abbrechen"];
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response) {
        completionHandler(response == NSAlertFirstButtonReturn);
    }];
}

- (void)webView:(WKWebView *)webView
    decidePolicyForNavigationAction:(WKNavigationAction *)navigationAction
    decisionHandler:(void (^)(WKNavigationActionPolicy))decisionHandler {
    (void)webView;
    NSURL *url = navigationAction.request.URL;
    BOOL localHTTP =
        [url.scheme.lowercaseString isEqualToString:@"http"] &&
        [url.host isEqualToString:@"127.0.0.1"] &&
        [url.port isEqual:self.startURL.port];
    BOOL harmlessInternal = [url.scheme.lowercaseString isEqualToString:@"about"];
    BOOL productWebsite =
        [url.scheme.lowercaseString isEqualToString:@"https"] &&
        ([url.host.lowercaseString isEqualToString:@"kienzledoku.de"] ||
         [url.host.lowercaseString isEqualToString:@"www.kienzledoku.de"]);
    if (productWebsite) {
        [[NSWorkspace sharedWorkspace] openURL:url];
        decisionHandler(WKNavigationActionPolicyCancel);
        return;
    }
    decisionHandler((localHTTP || harmlessInternal)
        ? WKNavigationActionPolicyAllow
        : WKNavigationActionPolicyCancel);
}

@end

static NSAlert *KienzledokuStartupAlert(NSString *category) {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.alertStyle = NSAlertStyleWarning;
    alert.messageText = @"kienzledoku konnte nicht gestartet werden";
    if ([category isEqualToString:@"commander"]) {
        alert.messageText = @"Commander konnte nicht abgefragt werden";
        alert.informativeText = @"Bitte prüfen, ob der Commander läuft und erreichbar ist. Während eines Serverupdates bitte dessen Abschluss abwarten und Kienzledoku danach erneut aus T2med öffnen. Es wurde noch keine Aufnahme gestartet.";
    } else if ([category isEqualToString:@"commander-auth"]) {
        alert.messageText = @"Commander-Zugang abgelehnt";
        alert.informativeText = @"Bitte den Commander-Token in den Kienzledoku-Einstellungen prüfen und danach erneut aus T2med öffnen. Es wurde noch keine Aufnahme gestartet.";
    } else {
        alert.informativeText = @"Bitte die Kienzledoku-Client-Einstellungen prüfen. Weitere technische Angaben stehen im Diagnoseprotokoll.";
    }
    [alert addButtonWithTitle:@"OK"];
    return alert;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc == 3 && strcmp(argv[1], "--startup-error") == 0) {
            NSApplication *application = [NSApplication sharedApplication];
            [application setActivationPolicy:NSApplicationActivationPolicyAccessory];
            [application activateIgnoringOtherApps:YES];
            [KienzledokuStartupAlert([NSString stringWithUTF8String:argv[2]]) runModal];
            return 0;
        }
        if (argc < 2 || argc > 3) {
            fprintf(stderr, "usage: kienzledoku_window http://127.0.0.1:PORT/ [icon.icns]\n");
            return 2;
        }

        char privateURL[8192];
        BOOL protocolFocus = strcmp(argv[1], "--foreground-url-stdin") == 0;
        if ((!protocolFocus && strcmp(argv[1], "--url-stdin") != 0) || !fgets(privateURL, sizeof(privateURL), stdin)) return 2;
        privateURL[strcspn(privateURL, "\r\n")] = 0;
        NSString *rawURL = [NSString stringWithUTF8String:privateURL];
        NSURL *url = [NSURL URLWithString:rawURL];
        BOOL valid =
            url != nil &&
            [url.scheme.lowercaseString isEqualToString:@"http"] &&
            [url.host isEqualToString:@"127.0.0.1"] &&
            url.port != nil;
        if (!valid) {
            fprintf(stderr, "Kienzledoku window accepts only loopback HTTP URLs\n");
            return 2;
        }

        NSApplication *application = [NSApplication sharedApplication];
        [application setActivationPolicy:NSApplicationActivationPolicyRegular];

        KienzledokuWindowDelegate *delegate =
            [[KienzledokuWindowDelegate alloc] init];
        delegate.startURL = url;
        delegate.protocolFocus = protocolFocus;
        if (argc == 3) {
            delegate.iconPath = [NSString stringWithUTF8String:argv[2]];
        }
        application.delegate = delegate;
        [application run];
    }
    return 0;
}

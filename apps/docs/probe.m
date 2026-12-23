#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
static FILE *f;
static int count;
static void sample(CALayer *l, double t){
    if(l.animationKeys.count){
        CALayer *p=l.presentationLayer;
        if(p) fprintf(f,"L,%.6f,%p,%.3f,%.3f,%.4f,%.4f,%.3f,%.3f,%s\n",t,l,p.position.x,p.position.y,p.opacity,p.transform.m11,p.bounds.size.width,p.bounds.size.height,l.animationKeys.firstObject.UTF8String);
    }
    for(CALayer *s in l.sublayers) sample(s,t);
}
@interface PreviewTick : NSObject
@end
@implementation PreviewTick
-(void)tick:(CADisplayLink*)d {
    double t=CACurrentMediaTime();
    fprintf(f,"D,%.6f,%.6f,%.6f,%d,%d,%.6f\n",t,d.timestamp,d.targetTimestamp,UIView.areAnimationsEnabled,UIAccessibilityIsReduceMotionEnabled(),NSDate.date.timeIntervalSince1970);
    for(UIScene *s in UIApplication.sharedApplication.connectedScenes)
        if([s isKindOfClass:UIWindowScene.class])
            for(UIWindow *w in ((UIWindowScene*)s).windows) if(!w.hidden) sample(w.layer,t);
    if(++count%15==0) fflush(f);
}
@end
void startPreviewTrace(void){
    dispatch_async(dispatch_get_main_queue(),^{
        if(f)return;
        f=fopen([NSTemporaryDirectory() stringByAppendingPathComponent:@"preview-display.csv"].fileSystemRepresentation,"w");
        if(!f)return;
        CADisplayLink *d=[CADisplayLink displayLinkWithTarget:[PreviewTick new] selector:@selector(tick:)];
        [d addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
    });
}

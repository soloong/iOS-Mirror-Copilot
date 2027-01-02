#import <UIKit/UIKit.h>

@interface Demo : UIViewController
@property(nonatomic,strong) UILabel *result;
@property(nonatomic) BOOL passed;
@property(nonatomic) NSInteger page;
@property(nonatomic) NSInteger generation;
@property(nonatomic,strong) UILabel *heading;
@property(nonatomic,strong) UILabel *badge;
@property(nonatomic,strong) UIButton *run;
@property(nonatomic,strong) UIButton *next;
@end

@implementation Demo
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.whiteColor;
    UIPanGestureRecognizer *pan = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(dragged:)];
    [self.view addGestureRecognizer:pan];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    self.badge = [UILabel new];
    self.badge.textColor = UIColor.systemTealColor;
    self.badge.font = [UIFont monospacedSystemFontOfSize:13 weight:UIFontWeightSemibold];
    UILabel *title = self.heading = [UILabel new];
    title.text = @"Mirror Copilot";
    title.font = [UIFont boldSystemFontOfSize:34];
    title.textColor = UIColor.labelColor;
    self.result = [UILabel new];
    self.result.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    self.result.adjustsFontForContentSizeCategory = YES;
    self.result.text = @"Ready";
    self.result.textColor = UIColor.systemBlueColor;
    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    button.configuration = [UIButtonConfiguration filledButtonConfiguration];
    [button setTitle:@"Run test" forState:UIControlStateNormal];
    [button addTarget:self action:@selector(runTest) forControlEvents:UIControlEventTouchUpInside];
    self.run = button;
    self.next = [UIButton buttonWithType:UIButtonTypeSystem];
    self.next.configuration = [UIButtonConfiguration tintedButtonConfiguration];
    [self.next addTarget:self action:@selector(nextPage) forControlEvents:UIControlEventTouchUpInside];
    for (UIView *view in @[title, button, self.result, self.next, self.badge]) {
        view.translatesAutoresizingMaskIntoConstraints = NO;
        [self.view addSubview:view];
        [view.centerXAnchor constraintEqualToAnchor:self.view.centerXAnchor].active = YES;
    }
    [NSLayoutConstraint activateConstraints:@[
        [self.badge.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:-220],
        [self.next.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:78],
        [self.next.widthAnchor constraintEqualToConstant:220],
        [self.next.heightAnchor constraintEqualToConstant:56],
        [title.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:-155],
        [self.result.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:-85],
        [button.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor],
        [button.widthAnchor constraintEqualToConstant:220],
        [button.heightAnchor constraintEqualToConstant:66]
    ]];
    [self displayPage:0];
}

- (void)nextPage { [self displayPage:(self.page+1)%3]; }

- (void)displayPage:(NSInteger)page {
    self.page=page;
    self.passed=NO;
    NSInteger token=++self.generation;
    self.badge.text=[NSString stringWithFormat:@"MIRROR LAB     /     0%ld   OF   03",(long)page+1];
    self.heading.text=@[@"Mirror Copilot",@"Motion studio",@"Signal board"][page];
    self.result.text=@[@"Ready",@"",@"Waiting"][page];
    [self.run setTitle:@[@"Run test",@"Replay animation",@"Show signal"][page] forState:UIControlStateNormal];
    [self.next setTitle:page==2?@"Start over":@"Next page" forState:UIControlStateNormal];
    for (UIView *item in self.view.subviews) {
        item.transform=CGAffineTransformMakeTranslation(45,0);
        item.alpha=.2;
    }
    [UIView animateWithDuration:.32 animations:^{
        for (UIView *item in self.view.subviews) {
            item.transform=CGAffineTransformIdentity;
            item.alpha=1;
        }
    }];
    if (page==1) [self typeLetter:0 token:token];
}

- (void)typeLetter:(NSUInteger)length token:(NSInteger)token {
    if (token!=self.generation) return;
    NSString *text=@"Hello, Copilot!";
    self.result.text=[text substringToIndex:length];
    if (length<text.length) {
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,80*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
            [self typeLetter:length+1 token:token];
        });
    }
}
- (void)dragged:(UIPanGestureRecognizer *)pan {
    if (pan.state != UIGestureRecognizerStateEnded) return;
    CGPoint delta = [pan translationInView:self.view];
    if (hypot(delta.x, delta.y) < 30) return;
    if (fabs(delta.x) > fabs(delta.y)) {
        [self displayPage:(self.page+(delta.x>0?2:1))%3];
    } else {
        self.result.text = delta.y > 0 ? @"Swiped down" : @"Swiped up";
    }
}
- (void)runTest {
    if (self.page==1) { [self displayPage:1]; return; }
    if (self.page==2) {
        NSInteger token=++self.generation;
        self.result.text=@"Signal received";
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,1200*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
            if (token==self.generation) self.result.text=@"Delivered";
        });
        return;
    }
    // A swipe changes the label without changing the test state.
    self.passed = !self.passed;
    self.result.text = self.passed ? @"Passed" : @"Ready";
}
@end

@interface Scene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end

@implementation Scene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session
      options:(UISceneConnectionOptions *)options {
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    self.window.rootViewController = [Demo new];
    [self.window makeKeyAndVisible];
}
@end

@interface App : UIResponder <UIApplicationDelegate>
@end
@implementation App
- (UISceneConfiguration *)application:(UIApplication *)app
        configurationForConnectingSceneSession:(UISceneSession *)session
        options:(UISceneConnectionOptions *)options {
    UISceneConfiguration *config = [[UISceneConfiguration alloc] initWithName:nil sessionRole:session.role];
    config.delegateClass = Scene.class;
    return config;
}
@end

int main(int argc, char *argv[]) {
    @autoreleasepool { return UIApplicationMain(argc, argv, nil, NSStringFromClass(App.class)); }
}

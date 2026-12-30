#import <UIKit/UIKit.h>

@interface Demo : UIViewController
@property(nonatomic,strong) UILabel *result;
@end

@implementation Demo
- (void)viewDidLoad {
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.whiteColor;
    UILabel *title = [UILabel new];
    title.text = @"Mirror Copilot";
    title.font = [UIFont boldSystemFontOfSize:34];
    title.textColor = UIColor.blackColor;
    self.result = [UILabel new];
    self.result.font = [UIFont boldSystemFontOfSize:28];
    self.result.text = @"Ready";
    self.result.textColor = UIColor.systemBlueColor;
    UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
    button.configuration = [UIButtonConfiguration filledButtonConfiguration];
    [button setTitle:@"Run test" forState:UIControlStateNormal];
    [button addTarget:self action:@selector(runTest) forControlEvents:UIControlEventTouchUpInside];
    for (UIView *view in @[title, button, self.result]) {
        view.translatesAutoresizingMaskIntoConstraints = NO;
        [self.view addSubview:view];
        [view.centerXAnchor constraintEqualToAnchor:self.view.centerXAnchor].active = YES;
    }
    [NSLayoutConstraint activateConstraints:@[
        [title.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:-155],
        [self.result.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:-85],
        [button.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor],
        [button.widthAnchor constraintEqualToConstant:220],
        [button.heightAnchor constraintEqualToConstant:66]
    ]];
}
- (void)runTest {
    self.result.text = [self.result.text isEqualToString:@"Ready"] ? @"Passed" : @"Ready";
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

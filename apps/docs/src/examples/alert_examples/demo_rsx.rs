use components::rsx;
use nsh_core::prelude::IntoElement;
use nsh_icon::icon;
use nsh_icon_lucide::Lucide;

pub fn example() -> impl IntoElement {
    rsx! {
        <Div class="w-full gap-4">
            <Alert icon={icon(Lucide::CircleCheck)}>
                <AlertTitle>Payment successful</AlertTitle>
                <AlertDescription>
                    "Your payment of $29.99 has been processed. A receipt has been sent to your email address."
                </AlertDescription>
            </Alert>
            <Alert icon={icon(Lucide::Info)}>
                <AlertTitle>New feature available</AlertTitle>
                <AlertDescription>
                    "We've added dark mode support. You can enable it in your account settings."
                </AlertDescription>
            </Alert>
        </Div>
    }
}

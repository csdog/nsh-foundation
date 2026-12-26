package org.nshprobe;
import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.view.View;
import android.view.Gravity;
import android.widget.FrameLayout;
import android.util.Log;
public final class AndroidControl extends Activity {
  final Handler h = new Handler();
  View card,dim;
  int dp(int v){return Math.round(getResources().getDisplayMetrics().density*v);}
  @Override protected void onCreate(Bundle saved){
    super.onCreate(saved);
    FrameLayout root=new FrameLayout(this);
    root.setBackgroundColor(0xffffffff);
    dim=new View(this);dim.setBackgroundColor(0x61000000);dim.setAlpha(0f);
    card=new View(this);card.setBackgroundColor(0xff101010);card.setAlpha(0f);
    root.addView(dim,new FrameLayout.LayoutParams(-1,-1));
    FrameLayout.LayoutParams params=new FrameLayout.LayoutParams(dp(300),dp(140),Gravity.BOTTOM|Gravity.CENTER_HORIZONTAL);
    params.bottomMargin=dp(32);
    root.addView(card,params);
    setContentView(root);
    h.postDelayed(()->step(0),2000);
  }
  void step(int i){
    boolean opening=i%2==0;
    boolean backdrop=((i/2)%4==1||(i/2)%4==2);
    Log.i("NativeProbe",System.currentTimeMillis()+","+opening+","+backdrop+","+SystemClock.uptimeMillis());
    if(backdrop)dim.animate().alpha(opening?1f:0f).setDuration(160).start();
    card.animate().alpha(opening?1f:0f).setDuration(opening?280:220).start();
    if(i<19)h.postDelayed(()->step(i+1),1100);
  }
}

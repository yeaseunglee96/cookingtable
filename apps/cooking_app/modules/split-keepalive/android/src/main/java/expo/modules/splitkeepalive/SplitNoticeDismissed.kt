package expo.modules.splitkeepalive

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent

/**
 * S15P31E109-938 (vc5 QA): the delete intent of the ongoing "영상 보내는 중" notice. Android 14+ lets a person swipe away a foreground
 * service notice, and some phones remove it with "모두 지우기"; the upload and the analysis wait go on without it, so it is put back
 * while they do (SplitKeepAliveService.redraw). Not exported: only this app's own notice can send it.
 */
class SplitNoticeDismissed : BroadcastReceiver() {
  override fun onReceive(context: Context, intent: Intent) {
    if (intent.action == ACTION) SplitKeepAliveService.redraw(context)
  }

  companion object {
    const val ACTION = "expo.modules.splitkeepalive.NOTICE_DISMISSED"
  }
}

package expo.modules.splitkeepalive

import android.os.Handler
import android.os.Looper
import expo.modules.kotlin.Promise
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition
import expo.modules.kotlin.records.Field
import expo.modules.kotlin.records.Record

// S15P31E109-795. What the app (src/lib/bgSplit.ts) asks for: start the foreground service with a first notice, redraw it, and end it
// (optionally leaving one final notice). The words come from src/lib/bgnotice.ts; nothing here decides them.
class NoticeRecord : Record {
  @Field var title: String = ""
  @Field var body: String = ""
  @Field var sub: String = ""
  @Field var progress: Int = -1
  @Field var indeterminate: Boolean = false
  @Field var url: String = ""
  @Field var since: Double = 0.0
  @Field var closeTitle: String = ""
  @Field var closeBody: String = ""
  /** S15P31E109-796: four parts of the bar, one per stage */
  @Field var segments: List<Int> = emptyList()

  fun toNotice() = Notice(title, body, sub, progress, indeterminate, url, since.toLong(), closeTitle, closeBody, segments)
}

class FinalRecord : Record {
  @Field var title: String = ""
  @Field var body: String = ""
  @Field var url: String = ""

  fun toNotice() = Notice(title, body, "", -1, false, url, 0L, "", "")
}

class SplitKeepAliveModule : Module() {
  private val waitHandler = Handler(Looper.getMainLooper())

  override fun definition() = ModuleDefinition {
    Name("SplitKeepAlive")

    // Resolve the next polling wait from Android, independent of paused UI frames.
    AsyncFunction("waitForUpdate") { milliseconds: Int, promise: Promise ->
      waitHandler.postDelayed({ promise.resolve(null) }, milliseconds.coerceIn(50, 60000).toLong())
      Unit
    }

    OnDestroy {
      waitHandler.removeCallbacksAndMessages(null)
    }

    /** false when the phone refused (e.g. the app is already in the background on Android 12+) */
    Function("start") { notice: NoticeRecord ->
      val context = appContext.reactContext ?: return@Function false
      SplitKeepAliveService.start(context, notice.toNotice())
    }

    Function("update") { notice: NoticeRecord ->
      appContext.reactContext?.let { SplitKeepAliveService.update(it, notice.toNotice()) }
      Unit
    }

    Function("finish") { final: FinalRecord? ->
      appContext.reactContext?.let { SplitKeepAliveService.finish(it, final?.toNotice()) }
      Unit
    }

    Function("isRunning") {
      SplitKeepAliveService.running
    }
  }
}

package expo.modules.splitkeepalive

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.Uri
import android.os.Build
import android.widget.RemoteViews
import com.facebook.react.HeadlessJsTaskService
import com.facebook.react.bridge.Arguments
import com.facebook.react.jstasks.HeadlessJsTaskConfig

data class Notice(
  val title: String,
  val body: String,
  val sub: String,
  val progress: Int,
  val indeterminate: Boolean,
  val url: String,
  val since: Long,
  val closeTitle: String,
  val closeBody: String,
  /** S15P31E109-796: the bar in four parts (100 done, 0 not yet, 0-100 this stage, -1 moving); empty = the plain one-part bar */
  val segments: List<Int> = emptyList(),
)

/**
 * S15P31E109-795. A foreground service ("dataSync") that keeps the app's process and JS running while the original video goes up and
 * while the app follows the server's analysis, with one ongoing notification in the status bar.
 *
 * The task ("SplitKeepAlive", registered in src/lib/bgSplit.ts) holds the runtime and a partial wake lock until the app's run ends.
 * The connected phone still paused frame-based JS timers after Home with a headless task active. Polling therefore waits through
 * SplitKeepAliveModule.waitForUpdate, which resolves from Android's message queue instead of waiting for a UI frame.
 *
 * What it does not do: survive the app being swiped away or killed. Then it leaves a notice saying what stopped and ends (START_NOT_STICKY).
 */
class SplitKeepAliveService : HeadlessJsTaskService() {
  private var taskStarted = false

  override fun onCreate() {
    super.onCreate()
    // startForeground has to follow startForegroundService quickly; do it first, with whatever notice is known
    goForeground(current ?: placeholder(this))
  }

  override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
    val notice = current
    if (notice == null) {
      stopForegroundCompat()
      stopSelf()
      return START_NOT_STICKY
    }
    goForeground(notice)
    if (!taskStarted) {
      taskStarted = true
      startTask(HeadlessJsTaskConfig(TASK, Arguments.createMap(), 0L, true))
    }
    return START_NOT_STICKY
  }

  /** the app was swiped away from the recent apps: say plainly what stopped, then end */
  override fun onTaskRemoved(rootIntent: Intent?) {
    closeWithNotice(current)
    super.onTaskRemoved(rootIntent)
  }

  /** Android 15+: a dataSync service may run 6 hours a day; past that the phone asks it to stop */
  override fun onTimeout(startId: Int, fgsType: Int) {
    closeWithNotice(current)
  }

  override fun onDestroy() {
    running = false
    super.onDestroy()
  }

  private fun closeWithNotice(notice: Notice?) {
    running = false
    closed = true
    current = null
    if (notice != null && notice.closeTitle.isNotEmpty()) {
      manager(this).notify(FINAL_ID, build(this, Notice(notice.closeTitle, notice.closeBody, notice.sub, -1, false, notice.url, 0L, "", ""), false))
    }
    stopForegroundCompat()
    stopSelf()
  }

  private fun goForeground(notice: Notice) {
    val n = build(this, notice, true)
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) startForeground(ONGOING_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
    else startForeground(ONGOING_ID, n)
  }

  // minSdk is 24 (expo-modules-core), so the flag form is always there
  private fun stopForegroundCompat() = stopForeground(STOP_FOREGROUND_REMOVE)

  companion object {
    const val TASK = "SplitKeepAlive"
    private const val CHANNEL_PROGRESS = "split-progress"
    private const val CHANNEL_DONE = "split-done"
    private const val ONGOING_ID = 7301
    private const val FINAL_ID = 7302

    @Volatile var running = false
      private set
    @Volatile private var current: Notice? = null
    /** set when the app was swiped away or timed out: later calls from a JS that is still alive must not claim anything */
    @Volatile private var closed = false

    fun start(context: Context, notice: Notice): Boolean {
      channels(context)
      current = notice
      closed = false
      val intent = Intent(context, SplitKeepAliveService::class.java)
      return try {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) context.startForegroundService(intent) else context.startService(intent)
        running = true
        true
      } catch (e: Exception) {
        // ForegroundServiceStartNotAllowedException (app already in the background) and the like: the app goes on as before, without it
        current = null
        running = false
        false
      }
    }

    fun update(context: Context, notice: Notice) {
      if (!running || closed) return
      current = notice
      manager(context).notify(ONGOING_ID, build(context, notice, true))
    }

    /**
     * S15P31E109-938 (vc5 QA): the progress notice went away with 알림창 "모두 지우기". Since Android 14 a person can swipe away even an ongoing
     * foreground service notice (and some phones clear it with "모두 지우기"); the service itself keeps running. The notice's delete intent
     * (SplitNoticeDismissed) calls this, and the same notice is put back at once while the upload or the analysis is still going.
     * After the end (finish, a swipe of the app, the time limit) running is false or closed is set, and nothing comes back.
     */
    fun redraw(context: Context) {
      val n = current
      if (!running || closed || n == null) return
      manager(context).notify(ONGOING_ID, build(context, n, true))
    }

    fun finish(context: Context, final: Notice?) {
      val wasClosed = closed
      running = false
      current = null
      context.stopService(Intent(context, SplitKeepAliveService::class.java))
      manager(context).cancel(ONGOING_ID)
      if (final != null && !wasClosed) {
        channels(context)
        manager(context).notify(FINAL_ID, build(context, final, false))
      }
    }

    private fun manager(context: Context) = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager

    private fun channels(context: Context) {
      if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
      val m = manager(context)
      // low: the ongoing progress makes no sound and does not pop up
      m.createNotificationChannel(NotificationChannel(CHANNEL_PROGRESS, "영상 보내기·분석 진행", NotificationManager.IMPORTANCE_LOW).apply {
        description = "원본 영상을 보내고 단계를 나누는 동안 진행 상황을 보여 줘요"
        setShowBadge(false)
      })
      m.createNotificationChannel(NotificationChannel(CHANNEL_DONE, "단계 나누기 결과", NotificationManager.IMPORTANCE_DEFAULT).apply {
        description = "단계 나누기가 끝나거나 멈추면 한 번 알려 줘요"
      })
    }

    private fun placeholder(@Suppress("UNUSED_PARAMETER") context: Context) = Notice("영상을 보내고 있어요", "", "", -1, false, "", 0L, "", "")

    private val SEGMENT_IDS = intArrayOf(R.id.split_seg0, R.id.split_seg1, R.id.split_seg2, R.id.split_seg3)

    /** S15P31E109-796 (시안 A): the big finish time, the bar in four parts and (opened) the stage line, under the system's own header */
    private fun segmentViews(context: Context, layout: Int, n: Notice, withBody: Boolean): RemoteViews {
      val v = RemoteViews(context.packageName, layout)
      // "오후 3:41쯤 끝나요 · 약 9분": the time big on the left, the minutes on the right (시안 A); a title without " · " fills the line
      val parts = n.title.split(" · ", limit = 2)
      v.setTextViewText(R.id.split_title, parts[0])
      v.setTextViewText(R.id.split_eta, if (parts.size > 1) parts[1] else "")
      if (withBody) v.setTextViewText(R.id.split_body, n.body)
      n.segments.take(SEGMENT_IDS.size).forEachIndexed { i, value ->
        v.setProgressBar(SEGMENT_IDS[i], 100, value.coerceIn(0, 100), value < 0)
      }
      return v
    }

    private fun open(context: Context, url: String): PendingIntent {
      val intent = if (url.isNotEmpty()) {
        Intent(Intent.ACTION_VIEW, Uri.parse(url)).setPackage(context.packageName)
      } else {
        context.packageManager.getLaunchIntentForPackage(context.packageName) ?: Intent()
      }
      intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
      return PendingIntent.getActivity(context, url.hashCode(), intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }

    /** an explicit broadcast to this app's own receiver (not exported), sent when the ongoing notice is dismissed */
    private fun dismissed(context: Context): PendingIntent {
      val intent = Intent(context, SplitNoticeDismissed::class.java).setAction(SplitNoticeDismissed.ACTION)
      return PendingIntent.getBroadcast(context, ONGOING_ID, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }

    @Suppress("DEPRECATION")
    private fun builder(context: Context, channel: String): Notification.Builder =
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) Notification.Builder(context, channel) else Notification.Builder(context)

    private fun build(context: Context, n: Notice, ongoing: Boolean): Notification {
      channels(context)
      val b = builder(context, if (ongoing) CHANNEL_PROGRESS else CHANNEL_DONE)
      b.setSmallIcon(R.drawable.ic_status_warm_pan)
        .setContentTitle(n.title)
        .setContentText(n.body)
        .setOngoing(ongoing)
        .setOnlyAlertOnce(true)
        .setAutoCancel(!ongoing)
        .setCategory(if (ongoing) Notification.CATEGORY_PROGRESS else Notification.CATEGORY_STATUS)
        .setContentIntent(open(context, n.url))
      // S15P31E109-938: an ongoing notice that is swiped or cleared away is put back (redraw); the final notice may be cleared as usual
      if (ongoing) b.setDeleteIntent(dismissed(context))
      if (n.sub.isNotEmpty()) b.setSubText(n.sub)
      if (ongoing && n.segments.size == SEGMENT_IDS.size) {
        // the title and text stay set above for screen readers and for phones that do not draw custom views
        b.setStyle(Notification.DecoratedCustomViewStyle())
          .setCustomContentView(segmentViews(context, R.layout.split_notice_small, n, false))
          .setCustomBigContentView(segmentViews(context, R.layout.split_notice_big, n, true))
      } else if (ongoing && (n.progress >= 0 || n.indeterminate)) b.setProgress(100, n.progress.coerceIn(0, 100), n.indeterminate)
      if (ongoing && n.since > 0) {
        b.setWhen(n.since).setShowWhen(true).setUsesChronometer(true)
      } else {
        b.setShowWhen(!ongoing)
      }
      if (!ongoing) b.setStyle(Notification.BigTextStyle().bigText(n.body))
      if (ongoing && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) b.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
      return b.build()
    }
  }
}

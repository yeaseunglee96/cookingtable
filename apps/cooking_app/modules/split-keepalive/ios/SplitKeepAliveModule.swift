// S15P31E109-795. iOS gives an app that leaves the screen only a short time (about 30 seconds, decided by iOS) to finish what it was
// doing. This asks for that time while the original video is being sent, so the piece in flight can finish; after that iOS suspends
// the app and the upload goes on when the app is opened again (the upload resumes from the pieces the server already has).
// There is no ongoing progress notification on iOS and no polling of the server in the background.
import ExpoModulesCore
import UIKit

public final class SplitKeepAliveModule: Module {
  private var task: UIBackgroundTaskIdentifier = .invalid

  public func definition() -> ModuleDefinition {
    Name("SplitKeepAlive")

    Function("start") { (_: [String: Any]) -> Bool in
      DispatchQueue.main.async { self.begin() }
      return true
    }

    // the notice text is Android-only; iOS has nothing to redraw
    Function("update") { (_: [String: Any]) in }

    Function("finish") { (_: [String: Any]?) in
      DispatchQueue.main.async { self.end() }
    }

    Function("isRunning") { () -> Bool in
      return self.task != .invalid
    }
  }

  private func begin() {
    end()
    task = UIApplication.shared.beginBackgroundTask(withName: "SplitKeepAlive") { [weak self] in
      // iOS's time is up: give it back, or iOS ends the app
      self?.end()
    }
  }

  private func end() {
    if task != .invalid {
      UIApplication.shared.endBackgroundTask(task)
      task = .invalid
    }
  }
}

import AppKit

// Build with -D SNAPSHOT -D PANEL_TEST and the app sources. No WDA connection.
extension Desktop {
  func checkSidebar() {
    precondition(shortcuts["select"]?.isEnabled == true)
    precondition(shortcuts["record"]?.isEnabled == false)
    performTool("select", title: "")
    precondition(selecting)
    preview.gesture?(["x": 30, "y": 50, "end_x": 10, "end_y": 80])
    precondition(region == [10, 50, 21, 31] && !selecting && shortcuts["ocr"]?.isEnabled == true)
    performTool("clear", title: "")
    precondition(region == nil && shortcuts["ocr"]?.isEnabled == false)
    performTool("select", title: "")
    preview.cancelOperation(nil)
    precondition(!selecting)
    folds[0].performClick(nil)
    precondition(visualRows.isHidden)
    folds[0].performClick(nil)
    precondition(!visualRows.isHidden)
    enabled = true
    manual = false
    updatePanel()
    precondition(
      shortcuts["record"]?.isEnabled == true && shortcuts["uninstall_app"]?.isEnabled == false)
    bound = true
    archived = true
    updatePanel()
    precondition(
      shortcuts["read_log"]?.isEnabled == true && shortcuts["video_start"]?.isEnabled == true)
    enabled = false
    manual = true
    bound = false
    archived = false
    updatePanel()
    precondition(
      shortcuts["read_log"]?.isEnabled == false && shortcuts["video_start"]?.isEnabled == false)
    window.contentView?.layoutSubtreeIfNeeded()
  }
}

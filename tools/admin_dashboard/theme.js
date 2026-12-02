// 첫 그림 전에 저장된 밝기 선택을 적용해 깜빡임을 막는다. 저장소를 못 쓰면 자동.
(function () {
  var choice = "auto";
  try { choice = localStorage.getItem("admin-theme") || "auto"; } catch (e) {}
  if (choice === "light" || choice === "dark") document.documentElement.setAttribute("data-theme", choice);
})();

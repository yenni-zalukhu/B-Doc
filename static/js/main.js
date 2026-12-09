document.addEventListener("DOMContentLoaded", function () {
  const toggleBtn = document.getElementById("sidebarToggleBtn");
  const sidebar = document.getElementById("bdocSidebar");

  if (!toggleBtn || !sidebar) {
    return;
  }

  toggleBtn.addEventListener("click", function () {
    if (window.innerWidth < 992) {
      sidebar.classList.toggle("is-open");
    } else {
      sidebar.classList.toggle("is-collapsed");
    }
  });
});

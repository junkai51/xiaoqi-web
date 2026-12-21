if ("serviceWorker" in navigator && window.isSecureContext) {
  navigator.serviceWorker.register("/sw.js").catch(() => {
    console.warn("离线说明页暂时不可用。");
  });
}
const install=document.querySelector("#install");
window.addEventListener("beforeinstallprompt",event=>{
  if(!install)return;
  event.preventDefault();
  install.hidden=false;
  install.onclick=async()=>{
    await event.prompt();
    install.hidden=true;
  };
});
window.addEventListener("pageshow",e=>{if(e.persisted) location.reload();});
const status=document.createElement("div");
status.className="offline-bar";
status.role="status";
document.body.prepend(status);
function connection() {
  status.hidden=navigator.onLine;
  status.textContent="网络已断开。请在重连后核对计时和奖励。";
}
connection();
window.addEventListener("online",connection);
window.addEventListener("offline",connection);

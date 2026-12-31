/* ZEHN AI — accessible micro-interactions inspired by modern UI motion patterns. */
(()=>{
  const reduced=window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const interactive=".quick,.toolcard,.listrow,.navbtn,.agentpill,.primary,.secondary,.chatcomposer button,.promptbox button";
  if(!reduced){
    document.addEventListener("click",event=>{
      const el=event.target.closest(interactive);
      if(!el||el.disabled||el.getAttribute("aria-disabled")==="true")return;
      const rect=el.getBoundingClientRect();
      const ripple=document.createElement("span");
      ripple.className="ui-ripple";
      ripple.style.left=(event.clientX-rect.left)+"px";
      ripple.style.top=(event.clientY-rect.top)+"px";
      el.appendChild(ripple);
      ripple.addEventListener("animationend",()=>ripple.remove(),{once:true});
    },{passive:true});
  }
  const syncNavigation=()=>{
    document.querySelectorAll(".navbtn").forEach(button=>{
      if(button.classList.contains("active"))button.setAttribute("aria-current","page");
      else button.removeAttribute("aria-current");
    });
  };
  syncNavigation();
  const observer=new MutationObserver(syncNavigation);
  observer.observe(document.body,{subtree:true,attributes:true,attributeFilter:["class"]});
})();

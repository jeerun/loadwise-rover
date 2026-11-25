// Preserve the full network digest. Recognize only the narrow, trailing Cloudflare JS detector.
export async function publicSquareIdentity(raw){
  if(raw===undefined){
    const response=await fetch(location.pathname,{credentials:"omit",cache:"reload"});
    if(!response.ok)throw Error("Public map unavailable");
    raw=await response.arrayBuffer();
  }
  const html=new TextDecoder().decode(raw);
  const digest=async b=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b)),v=>v.toString(16).padStart(2,"0")).join("");
  const wire=await digest(raw),suffix="</body></html>\n",start=html.lastIndexOf("<script>");
  let origin=html,edgeBytes=0;
  if(start>=0&&html.endsWith(suffix)){
    const addition=html.slice(start,-suffix.length);
    if(addition.length<2600&&addition.startsWith("<script>(function(){function c(){")&&
       addition.endsWith("</script>")&&addition.includes("window.__CF$cv$params=")&&
       addition.includes("/cdn-cgi/challenge-platform/scripts/jsd/main.js")&&addition.indexOf("<script",1)<0){
      origin=html.slice(0,start)+suffix;edgeBytes=addition.length;
    }
  }
  return {served_page_sha256:wire,application_html_sha256:await digest(new TextEncoder().encode(origin)),edge_script_bytes:edgeBytes};
}

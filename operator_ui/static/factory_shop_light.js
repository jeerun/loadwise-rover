let decodedShopLight;
function factoryShopLight(T){
  if(decodedShopLight)return decodedShopLight;
  const binary=Uint8Array.from(atob(document.getElementById("factoryHDR").textContent.trim()),c=>c.charCodeAt(0));
  const image=factoryHDRLoader().parse(binary.buffer);
  const map=new T.DataTexture(image.data,image.width,image.height,T.RGBAFormat,image.type);
  map.mapping=T.EquirectangularReflectionMapping;map.colorSpace=T.LinearSRGBColorSpace;
  map.flipY=true;map.minFilter=T.LinearFilter;map.magFilter=T.LinearFilter;
  map.generateMipmaps=false;map.needsUpdate=true;
  return decodedShopLight=map;
}

const path=require('node:path');const fs=require('node:fs');
if(!process.versions.electron){
  const {spawnSync}=require('node:child_process');
  const binary=require(path.resolve(__dirname,'../../..','node_modules/electron'));
  const childEnv={...process.env};
  delete childEnv.ELECTRON_RUN_AS_NODE;
  const result=spawnSync(binary,[__filename],{stdio:'inherit',env:childEnv});
  process.exit(result.status??1);
} else {
  const {app,BrowserWindow}=require('electron');const http=require('node:http');
  const root=path.resolve(__dirname,'../app/build/generated/avatarAssets/avatar');
  app.commandLine.appendSwitch('enable-unsafe-swiftshader');
  let server,win;
  const delay=ms=>new Promise(r=>setTimeout(r,ms));
  app.whenReady().then(async()=>{
    server=http.createServer((req,res)=>{
      const raw=new URL(req.url,'http://localhost').pathname;
      const file=path.resolve(root,'.'+(raw==='/'?'/index.html':raw));
      if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);res.end();return;}
      const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.vrm':'application/octet-stream','.glb':'application/octet-stream'};
      res.setHeader('Content-Type',mime[path.extname(file)]||'application/octet-stream');fs.createReadStream(file).pipe(res);
    });
    await new Promise(r=>server.listen(0,'127.0.0.1',r));
    win=new BrowserWindow({width:380,height:500,show:false,webPreferences:{contextIsolation:true,nodeIntegration:false,sandbox:true,backgroundThrottling:false}});
    await win.loadURL('http://127.0.0.1:'+server.address().port+'/');
    for(const family of ['female','male','robot']){
      await win.webContents.executeJavaScript('window.companionAvatar.update('+JSON.stringify({family,state:'listening',scale:100})+')');
      let diagnostic;
      for(let attempt=0;attempt<180;attempt++){
        diagnostic=await win.webContents.executeJavaScript('window.companionAvatar.diagnostics()');
        if(diagnostic.loaded===family&&!diagnostic.pending)break;
        await delay(250);
      }
      const rigged=family==='robot'
        ? diagnostic.expressive===true&&diagnostic.animations>0
        : diagnostic.vrm===true&&diagnostic.bones>=10&&diagnostic.texturedMaterials>0;
      if(diagnostic.loaded!==family||!diagnostic.inView||!rigged||diagnostic.skinnedMeshes<1)throw Error('Android shared renderer failed '+JSON.stringify(diagnostic));
      if(family!=='robot'){
        await win.webContents.executeJavaScript('window.companionAvatar.update('+JSON.stringify({family,state:'speaking',viseme:{aa:.95},level:.5})+')');await delay(80);
        const mouth=await win.webContents.executeJavaScript('window.companionAvatar.diagnostics().phoneticMouthWeight');
        if(mouth<.9)throw Error('Phonetic cue not applied to real VRM');
      }
      await win.webContents.executeJavaScript('window.companionAvatar.update('+JSON.stringify({family,state:'idle',viseme:{aa:.95},level:1})+')');await delay(80);
      if(family!=='robot'&&await win.webContents.executeJavaScript('window.companionAvatar.diagnostics().phoneticMouthWeight')!==0)throw Error('Stop left mouth active');
      const image=await win.webContents.capturePage();if(image.isEmpty())throw Error('Avatar render capture empty');
      console.log('ANDROID_SHARED_WEBGL_AVATAR='+family+' PASS');
    }
    win.destroy();await new Promise(r=>server.close(r));app.exit(0);
  }).catch(error=>{console.error(error);if(win&&!win.isDestroyed())win.destroy();server?.close();app.exit(1);});
}

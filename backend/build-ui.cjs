// Trusted compiler: never execute a generated package script or Vite config.
const esbuild = require('esbuild');
const fs = require('fs');
const path = require('path');
const [root, entry, output] = process.argv.slice(2).map(p => path.resolve(p));
const modules = '/opt/ui-build/node_modules';
esbuild.build({entryPoints:[entry],bundle:true,outfile:output,format:'esm',jsx:'automatic',nodePaths:[modules],metafile:true,
  loader:{'.png':'file','.jpg':'file','.svg':'file','.woff2':'file','.woff':'file','.ttf':'file'},
  plugins:[{name:'confined-source',setup(build){build.onLoad({filter:/.*/},args=>{
    const real=fs.realpathSync(args.path);
    if(!real.startsWith(root+path.sep)&&!real.startsWith(modules+path.sep)) throw new Error('Import outside generated source is not allowed');
    if(/\.(c?jsx?|mjs|tsx?|json|css)$/.test(real)) return undefined;
    if(/\.(png|jpg|svg|woff2?|ttf)$/.test(real)) return undefined;
    throw new Error('Unsupported import: '+path.basename(real));
  })}}]
}).catch(error=>{console.error(error.message);process.exit(1)});

/* Shared inventory for Git worktrees and unpacked source deliveries. */
const fs=require('node:fs');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const extensions=/\.(py|js|cjs|mjs|ts|tsx|css|html|json|ps1|txt|in|yaml|yml|ini|toml)$/;
const namedInputs=new Set(['.gitignore','.gitattributes','.env.example']);

function sourceFiles(root){
 root=path.resolve(root);
 const top=spawnSync('git',['rev-parse','--show-toplevel'],{cwd:root,encoding:'utf-8',windowsHide:true});
 const canonical=value=>process.platform==='win32'?path.resolve(value).toLowerCase():path.resolve(value);
 const ownedGit=top.status===0&&canonical(top.stdout.trim())===canonical(root);
 const listed=ownedGit?spawnSync('git',['ls-files','-c','-o','--exclude-standard','-z'],{cwd:root,encoding:'utf-8',windowsHide:true}):{status:1};
 let names;
 if(listed.status===0)names=listed.stdout.split('\0');
 else{
  names=[];const excluded=new Set(['.git','node_modules','dist','ai-cache','test-results','__pycache__','.pytest_cache']);
  function walk(directory,prefix=''){for(const item of fs.readdirSync(directory,{withFileTypes:true})){if(item.isSymbolicLink())continue;const name=prefix+item.name;if(item.isDirectory()){if(!excluded.has(item.name)&&item.name!=='.venv'&&!item.name.startsWith('.venv-'))walk(path.join(directory,item.name),name+'/');}else if(item.isFile())names.push(name);}}
  walk(root);
 }
 return [...new Set(names)].filter(file=>{
  if(file==='SOURCE_MANIFEST.json'||file.startsWith('docs/validation/'))return false;
  const name=path.basename(file);
  if(name.startsWith('.env')&&name!=='.env.example')return false;
  return (extensions.test(file)||namedInputs.has(file))&&fs.existsSync(path.join(root,file));
 }).sort();
}
function fingerprint(root){
 const files=sourceFiles(root),hash=createHash('sha256');
 for(const file of files){hash.update(file+'\0');hash.update(fs.readFileSync(path.join(root,file)));}
 return {algorithm:'sha256 filename+NUL+bytes, sorted source/config/data; generated validation receipts excluded',fileCount:files.length,value:hash.digest('hex')};
}
module.exports={sourceFiles,fingerprint};

import {readFileSync,writeFileSync,mkdtempSync,unlinkSync,rmdirSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {execFileSync} from 'node:child_process'
import {pathToFileURL} from 'node:url'
import {web,desktop,WEB_PORT,DESKTOP_PORT} from './connect.mjs'

// operation() is sent to the editor as source text, so it must not use anything defined outside itself.

export async function operation(eda,job){
  const {name,action,plan}=job
  const check=(ok,msg)=>{if(!ok) throw Error(msg)}
  async function identity(){
    const project=await eda.dmt_Project.getCurrentProjectInfo()
    const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo()
    check(/^JLCBUJU-TEST-[a-z0-9_-]+$/i.test(name) && project?.friendlyName===name &&
      doc?.documentType===3 && project.uuid && doc.parentProjectUuid===project.uuid && doc.uuid,'Select designated practice PCB')
    return [project.uuid,doc.uuid].join('/')
  }
  const id=await identity()
  const guard=async()=>check(await identity()===id,'Document changed')
  const count=async()=>Promise.all(['Line','Via','Pour','Arc'].map(async k=>(await eda['pcb_Primitive'+k].getAll()).length))
  async function drc(){
    await guard()
    const errors=await eda.pcb_Drc.check(true,false,true)
    check(Array.isArray(errors),'Unknown DRC response')
    const leaves=x=>Array.isArray(x)?x.reduce((s,i)=>s+leaves(i),0):Array.isArray(x?.list)?leaves(x.list):1
    return {total:leaves(errors),groups:errors.map(g=>[g.name,leaves(g)])}
  }
  if(action==='drc')return drc()
  if(action==='rebuild'){
    check(job.apply,'Explicit rebuild required')
    const pours=await eda.pcb_PrimitivePour.getAll()
    check(pours.length>0,'No pours')
    for(const p of pours){
      await guard()
      await p.rebuildCopperRegion()
    }
    return {rebuilt:pours.length,drc:await drc(),saved:false}
  }
  if(action==='checkpoint'){
    check(job.apply,'Explicit checkpoint required')
    await guard()
    check(await eda.pcb_Document.save()===true,'Checkpoint failed')
    return {checkpoint:true,accepted:false,counts:await count()}
  }
  const parts=[],regions=[],noPlace=[],all=await eda.pcb_PrimitiveComponent.getAll()
  const bounds=async item=>{
    const b=await eda.pcb_Primitive.getPrimitivesBBox([item.primitiveId])
    check(b && [b.minX,b.minY,b.maxX,b.maxY].every(Number.isFinite),'No outline for '+(item.designator||item.primitiveId))
    return [b.minX,b.minY,b.maxX,b.maxY]
  }
  for(const c of all){
    check(c.layer===1 && c.designator,'Top layer components only')
    const pins=await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.primitiveId)
    check(Array.isArray(pins),'No pads for '+c.designator)
    const pads=pins.map(p=>{
      check(['RECT','OVAL','ELLIPSE'].includes(p.pad?.[0]) && Math.abs(p.rotation-90*Math.round(p.rotation/90))<1e-6,'Unsupported pad')
      const [kind,w,h]=p.pad
      return [p.net||'',p.x,p.y,...(Math.round(p.rotation)%180?[h,w]:[w,h]),p.layer]
    })
    parts.push({ref:c.designator,xy:[c.x,c.y],box:await bounds(c),locked:c.primitiveLock,pads})
  }
  parts.sort((a,b)=>a.ref.localeCompare(b.ref))
  for(const r of await eda.pcb_PrimitiveRegion.getAll()){
    if(r.ruleType?.includes(5))regions.push([r.layer,...await bounds(r)])
    if(r.ruleType?.includes(2))noPlace.push(await bounds(r))
  }
  const counts=await count()
  const snapshot=JSON.stringify([parts,regions,noPlace,counts])
  await guard()
  if(action==='capture')return {identity:id,snapshot,parts,regions,noPlace,counts}
  check(plan?.identity===id && plan.snapshot===snapshot && !counts.some(Boolean),'Stale plan or existing copper')
  check(job.apply===true && (!plan.failed.length || action==='trial'),'Incomplete or unapproved plan')
  if(action==='place'){
    for(const [ref,x,y] of plan.moves){
      const c=all.find(it=>it.designator===ref)
      check(c && !c.primitiveLock && [x,y].every(Number.isFinite),'Locked or invalid part')
      await guard()
      const a=c.toAsync()
      a.setState_X(x);a.setState_Y(y)
      await a.done()
    }
    await guard()
    const updated=await eda.pcb_PrimitiveComponent.getAll()
    for(const [ref,x,y] of plan.moves){
      const c=updated.find(it=>it.designator===ref)
      check(c && Math.hypot(c.x-x,c.y-y)<.01,'Placement mismatch')
    }
    return {placed:plan.moves.length,saved:false}
  }
  check(['trial','route'].includes(action) && !plan.moves.length && plan.lines.length && plan.pours.length,'Invalid routing plan')
  const nets=new Set(parts.flatMap(c=>c.pads.map(p=>p[0])).filter(Boolean))
  for(const row of [...plan.lines,...plan.vias,...plan.pours]){
    check(nets.has(row[0]) && row.slice(1).every(Number.isFinite),'Invalid net or coordinate')
  }
  for(const v of plan.vias){
    await guard()
    check(await eda.pcb_PrimitiveVia.create(...v),'Via failed')
  }
  for(const l of plan.lines){
    await guard()
    check(await eda.pcb_PrimitiveLine.create(...l,false),'Track failed')
  }
  for(const [index,[net,layer,x,y,w,h,r]] of plan.pours.entries()){
    await guard()
    const shape=eda.pcb_MathPolygon.createPolygon(['R',x,y,w,h,0,r])
    check(shape,'Invalid pour outline')
    check(await eda.pcb_PrimitivePour.create(net,layer,shape,'solid',false,'Practice-'+layer+'-'+(index+1),1,10,false),'Pour failed')
  }
  const rebuild=async()=>{
    for(const p of await eda.pcb_PrimitivePour.getAll()){
      await guard()
      await p.rebuildCopperRegion()
    }
  }
  await rebuild()
  await guard()
  if(action==='trial')return {counts:await count(),drc:await drc(),saved:false,blocked:'Diagnostic trial, no final save'}
  if(typeof document==='undefined')return {counts:await count(),drc:await drc(),saved:false,blocked:'Teardrop UI unavailable'}
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
  function click(label){
    const hits=[...document.querySelectorAll('span,li,div')].filter(n=>!n.children.length && n.getClientRects().length && label.test(n.innerText?.trim()))
    check(hits.length===1,'Missing or ambiguous teardrop menu')
    hits[0].click()
  }
  click(/^工具\s*(\(T\))?$/)
  await wait(800)
  await guard()
  click(/^泪滴(\.\.\.|…)?$/)
  await wait(1200)
  for(const [key,val] of [['operationType','add'],['applyScope','all'],['tearShape','selected']]){
    const opt=document.querySelector('input[name="'+key+'"][value="'+val+'"]')
    if(opt && !opt.checked)opt.click()
    check(opt?.checked,'Missing teardrop option')
  }
  await guard()
  const buttons=[...document.querySelectorAll('button.addTearDrop')].filter(e=>e.getClientRects().length&&!e.disabled)
  check(buttons.length===1,'Teardrop action unavailable')
  buttons[0].click()
  await wait(8000)
  await rebuild()
  const result=await drc()
  await guard()
  if(result.total)return {drc:result,saved:false}
  check(await eda.pcb_Document.save()===true,'Save failed')
  await guard()
  return {counts:await count(),drc:result,saved:true,teardrops:'verify persisted file',reopenRequired:true}
}

// The CLI may print extra notice lines around its JSON reply, so take the last line that parses.
export function parseCli(text){
  for(const line of String(text||'').split(/\r?\n/).reverse()){
    if(!line.trim().startsWith('{'))continue
    try{return JSON.parse(line)}catch{}
  }
  try{return JSON.parse(text)}catch{throw Error('Unreadable CLI reply')}
}

function invokeCli(source){
  const session=process.env.JLCEDA_SESSION
  if(!session)throw Error('Set JLCEDA_SESSION to the session id printed by setup.py cli')
  const dir=mkdtempSync(join(tmpdir(),'jlcbuju-'))
  const file=join(dir,'command.js')
  try{
    writeFileSync(file,source,{mode:0o600})
    let text
    try{
      text=execFileSync(process.env.JLCEDA_CLI||'lceda-pro',
        ['invoke','--session',session,'--code-file',file,'--timeout','300000'],
        {encoding:'utf8',maxBuffer:16000000,windowsHide:true})
    }catch(error){
      // A failed call still prints its JSON error. Without any output the CLI itself is missing.
      if(!error.stdout)throw Error('Cannot run the EDA CLI. Set JLCEDA_CLI to lceda-pro.exe')
      text=error.stdout
    }
    const result=parseCli(text)
    if(!result.ok)throw Error('CLI '+JSON.stringify(result.error).slice(0,400))
    return result.value
  }finally{unlinkSync(file);rmdirSync(dir)}
}

const USAGE=`Usage: node practice.mjs <cli|web|desktop> <JLCBUJU-TEST-name> <action> [file] [--apply]
  capture <new file>          save a snapshot of the practice copy
  place|trial|route <plan>    apply a plan, requires --apply
  rebuild|checkpoint          requires --apply
  drc                         run the editor DRC and print the totals
Ports: JLCBUJU_WEB_PORT (default ${WEB_PORT}), JLCBUJU_DESKTOP_PORT (default ${DESKTOP_PORT})`

function port(name,fallback){
  const value=Number(process.env[name]||fallback)
  if(!Number.isInteger(value)||value<1||value>65535)throw Error(name+' must be a port number')
  return value
}

async function main(argv){
  const apply=argv.includes('--apply')
  const [mode,name,action,path]=argv.filter(a=>a!=='--apply')
  const actions=['capture','place','trial','route','drc','checkpoint','rebuild']
  if(!['cli','web','desktop'].includes(mode)||!name||!actions.includes(action))throw Error(USAGE)
  const needsFile=['capture','place','trial','route'].includes(action)
  if(needsFile&&!path)throw Error(action+' needs a file\n'+USAGE)
  const job={name,action,apply}
  if(needsFile&&action!=='capture')job.plan=JSON.parse(readFileSync(path,'utf8'))
  const source='async eda=>('+operation.toString()+')(eda,'+JSON.stringify(job)+')'
  const result=mode==='cli'?invokeCli('return await ('+source+')(eda);'):
    await (mode==='web'?web('http://127.0.0.1:'+port('JLCBUJU_WEB_PORT',WEB_PORT),source):
      desktop('http://127.0.0.1:'+port('JLCBUJU_DESKTOP_PORT',DESKTOP_PORT),source))
  if(action==='capture'){
    writeFileSync(path,JSON.stringify(result),{flag:'wx'})
    console.log(result.parts.length,result.regions.length,result.counts)
    return 0
  }
  console.log(JSON.stringify(result))
  return result.blocked||result.total||result.drc?.total||action==='route'&&!result.saved?2:0
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  try{
    process.exitCode=await main(process.argv.slice(2))
  }catch(error){
    console.error(error.message)
    process.exitCode=1
  }
}

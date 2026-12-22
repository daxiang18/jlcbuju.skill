import test from 'node:test'
import assert from 'node:assert/strict'
import {createServer} from 'node:http'
import {WebSocketServer} from 'ws'
import {inspect,inspectDrc,inspectNetlist,inspectDump,web,desktop} from '../jlcbuju/scripts/connect.mjs'

const doc = {uuid:'fixture',documentType:3}
const list = n => ({getAll:async()=>Array(n).fill({})})
const eda = { dmt_SelectControl:{getCurrentDocumentInfo:async()=>doc},
  pcb_PrimitiveComponent:list(4), pcb_PrimitiveLine:list(7), pcb_PrimitiveVia:list(2) }
const expected = {documentType:3,components:4,lines:7,vias:2}

test('reject changed document', async()=>{
  let i=0
  await assert.rejects(inspect({...eda,dmt_SelectControl:{getCurrentDocumentInfo:()=>({...doc,uuid:String(++i)})}}),/changed/)
})

test('web and gateway loopback', async t=>{
  let count=1
  const server=createServer(async(req,res)=>{
    let value
    if(req.url==='/json/list') value=Array(count).fill({type:'page',url:'https://pro.lceda.cn/editor',
      webSocketDebuggerUrl:base.replace('http:','ws:')+'/devtools/page/fixture'})
    if(req.url==='/health') value={service:'easyeda-bridge',edaConnected:true}
    if(req.url==='/eda-windows') value={windows:Array(count).fill({connected:true,windowId:'test'})}
    if(req.url==='/execute'){
      let text=''
      for await(const b of req) text+=b
      const {code,windowId}=JSON.parse(text)
      assert.equal(windowId,'test')
      assert.equal(code,'return await ('+inspect.toString()+')(eda);')
      value={success:true,result:await inspect(eda)}
    }
    res.end(JSON.stringify(value))
  })
  const ws=new WebSocketServer({server})
  ws.on('connection',s=>s.on('message',async raw=>{
    const {method,params}=JSON.parse(raw)
    assert.equal(method,'Runtime.evaluate')
    assert.ok(params.expression.includes(inspect.toString()))
    const value=await inspect(eda)
    s.send(JSON.stringify({id:1,result:{result:{value}}}))
  }))
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
  t.after(()=>{ws.close();server.close()})
  const base='http://127.0.0.1:'+server.address().port
  assert.deepEqual(await desktop(base),expected)
  assert.deepEqual(await web(base),expected)
  count=2
  await assert.rejects(desktop(base),/exactly one/)
  await assert.rejects(web(base),/exactly one/)
})

import {operation,parseCli} from '../jlcbuju/scripts/practice.mjs'

test('practice copy guard and nested DRC',async()=>{
  const project={friendlyName:'JLCBUJU-TEST-demo',uuid:'fixture'}
  const mock={
    dmt_Project:{getCurrentProjectInfo:async()=>project},
    dmt_SelectControl:{getCurrentDocumentInfo:async()=>({...doc,parentProjectUuid:'fixture'})},
    pcb_Drc:{check:async()=>[{name:'unconnected',list:[{list:[{},{}]}]}]}
  }
  const job={action:'drc',name:project.friendlyName}
  assert.equal((await operation(mock,job)).total,2)
  await assert.rejects(operation(mock,{...job,name:'original'}),/designated/)
  await assert.rejects(operation(mock,{...job,action:'checkpoint'}),/Explicit/)
})

test('empty DRC categories count as zero',async()=>{
  const project={friendlyName:'JLCBUJU-TEST-demo',uuid:'fixture'}
  const mock={
    dmt_Project:{getCurrentProjectInfo:async()=>project},
    dmt_SelectControl:{getCurrentDocumentInfo:async()=>({...doc,parentProjectUuid:'fixture'})},
    pcb_Drc:{check:async()=>[{name:'clearance',list:[]},{name:'unconnected',list:[{name:'GND',list:[{}]}]}]}
  }
  const result=await operation(mock,{action:'drc',name:project.friendlyName})
  assert.deepEqual(result,{total:1,groups:[['clearance',0],['unconnected',1]]})
})

test('gateway error text is kept',async t=>{
  const server=createServer((req,res)=>{
    if(req.url==='/health')return res.end(JSON.stringify({service:'easyeda-bridge',edaConnected:true}))
    if(req.url==='/eda-windows')return res.end(JSON.stringify({windows:[{connected:true,windowId:'test'}]}))
    res.statusCode=500
    res.end(JSON.stringify({success:false,error:'Select designated practice PCB'}))
  })
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
  t.after(()=>server.close())
  await assert.rejects(desktop('http://127.0.0.1:'+server.address().port),/designated practice/)
})

test('CLI reply with notice lines',()=>{
  assert.deepEqual(parseCli('notice\n{"ok":true,"value":3}\nwarning: png\n'),{ok:true,value:3})
  assert.deepEqual(parseCli('{\n "ok": false\n}'),{ok:false})
  assert.throws(()=>parseCli('not json'),/Unreadable/)
})

test('read-only DRC detail and netlist export', async()=>{
  const mock = {
    dmt_SelectControl:{getCurrentDocumentInfo:async()=>doc},
    pcb_Drc:{check:async()=>[{name:'Connection Error',list:[{name:'GND',list:[{
      ruleName:'Common',layer:'Top Layer',
      obj1:{typeName:'SMD Pad',suffix:'(GND): U1_17'},
      explanation:{param:{type:'ConnectError'},errData:{position:{x:10,y:20}}}
    }]}]}]},
    pcb_PrimitiveComponent:{
      getAll:async()=>[{designator:'U1',primitiveId:'c1'}],
      getAllPinsByPrimitiveId:async()=>[{padNumber:'1',net:'GND'},{padNumber:'2',net:''}]
    }
  }
  const drc = await inspectDrc(mock)
  assert.equal(drc.total,1)
  assert.deepEqual(drc.groups,[['Connection Error',1]])
  assert.equal(drc.items[0].obj1,'SMD Pad(GND): U1_17')
  const net = await inspectNetlist(mock)
  assert.deepEqual(net,{'U1.1':'GND','U1.2':null})
  const dump = await inspectDump({
    ...mock,
    dmt_Project:{getCurrentProjectInfo:async()=>({friendlyName:'Demo'})},
    pcb_PrimitiveLine:{getAll:async()=>[{net:'GND',layer:1,startX:0,startY:0,endX:100,endY:0,lineWidth:10}]},
    pcb_PrimitiveVia:{getAll:async()=>[{net:'GND',x:100,y:0,diameter:24,holeDiameter:12}]},
    pcb_PrimitivePour:{getAll:async()=>[{net:'GND',layer:1}]},
    sys_FileManager:{getDocumentSource:async()=>'{"type":"TEARDROP"}||{}|\n'}
  })
  assert.equal(dump.project,'Demo')
  assert.equal(dump.pads.length,2)
  assert.equal(dump.teardrops,1)
  assert.equal(dump.drc.total,1)
})

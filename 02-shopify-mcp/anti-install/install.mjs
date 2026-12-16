// ME Shopify Storefront MCP v2. Public catalog only. Node 18+, no npm install.
import { homedir } from 'node:os';
import { join, dirname } from 'node:path';
import { realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createInterface } from 'node:readline';
import { randomUUID, createHash } from 'node:crypto';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { mkdir, lstat, readFile, rename, writeFile, unlink } from 'node:fs/promises';

const store = 'meet-wear-me.myshopify.com';
const endpoint = 'https://' + store + '/api/2026-10/graphql.json';
const name = 'me-shopify';
const self = fileURLToPath(import.meta.url);
const path = join(homedir(), '.gemini', 'me-shopify-workshop', 'install.mjs');
const config = join(homedir(), '.gemini', 'config', 'mcp_config.json');
const fields = `nodes { id title selectedOptions {name value} availableForSale price {amount currencyCode} }
  pageInfo {hasNextPage endCursor}`;
const first = `query Catalog($query:String) {
  shop { primaryDomain {host} }
  products(first:5, sortKey:ID, query:$query) {
    nodes {id title handle availableForSale variants(first:10){${fields}}}
  }
}`;
const more = `query Variants($id:ID!, $after:String!) {
  product(id:$id){variants(first:50, after:$after){${fields}}}
}`;

async function request(query, variables) {
  const response = await fetch(endpoint, {
    method:'POST', redirect:'error', signal:AbortSignal.timeout(20000),
    headers:{'Content-Type':'application/json'}, body:JSON.stringify({query,variables})
  });
  if (!response.ok) throw Error();
  const {data,errors} = await response.json();
  if (errors?.length || !data) throw Error();
  return data;
}

export async function catalog(query, get=request) {
  const data = await get(first,{query:query?.trim() || null});
  if (data.shop.primaryDomain.host !== store) throw Error();
  const products = [];
  for (const {variants,...product} of data.products.nodes) {
    let page=variants;
    const items=[...page.nodes], seen=new Set();
    while (page.pageInfo.hasNextPage) {
      const after=page.pageInfo.endCursor;
      if (!after || seen.has(after) || seen.size>=50) throw Error();
      seen.add(after);
      page=(await get(more,{id:product.id,after})).product.variants;
      items.push(...page.nodes);
    }
    products.push({...product,variants:items});
  }
  return {store, source:'Shopify Storefront API', queriedAt:new Date().toISOString(),products};
}

const tool = {
  name:'shopify_storefront_products',
  description:'Read up to five live public products with variants, options, prices, currencies and availability. Omit query for WP03-01. No admin status or inventory counts.',
  inputSchema:{type:'object',properties:{query:{type:'string',maxLength:200,description:'Optional Shopify product search, for example handle:example'}},additionalProperties:false},
  annotations:{readOnlyHint:true,destructiveHint:false,idempotentHint:true,openWorldHint:true}
};
const versions=['2025-11-25','2025-06-18','2025-03-26','2024-11-05'];
const fault=(code,message)=>({error:{code,message}});
async function respond({method,params}) {
  switch (method) {
    case 'initialize': return {result:{
      protocolVersion:versions.includes(params?.protocolVersion)?params.protocolVersion:versions[0],
      capabilities:{tools:{}},serverInfo:{name,version:'2.0.0'}}};
    case 'ping': return {result:{}};
    case 'tools/list': return {result:{tools:[tool]}};
    case 'tools/call': {
      const args=params?.arguments ?? {};
      if (params?.name!==tool.name || typeof args!=='object' || Array.isArray(args) ||
          Object.keys(args).some(k=>k!=='query') ||
          ('query' in args && (typeof args.query!=='string' || args.query.length>200)))
        return fault(-32602,'Invalid tool or parameters');
      try {
        const text=JSON.stringify(await catalog(args.query));
        return {result:{content:[{type:'text',text}]}};
      } catch {
        return {result:{isError:true,content:[{type:'text',text:'店铺公开商品查询失败，请检查网络与店铺可用性。'}]}};
      }
    }
    default: return fault(-32601,'Method not found');
  }
}

async function serve() {
  const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
  for await (const line of lines) {
    let packet;
    try { packet=JSON.parse(line); } catch {
      console.log(JSON.stringify({jsonrpc:'2.0',id:null,...fault(-32700,'Parse error')}));
      continue;
    }
    if (packet?.jsonrpc!=='2.0' || typeof packet.method!=='string') {
      console.log(JSON.stringify({jsonrpc:'2.0',id:null,...fault(-32600,'Invalid request')}));
      continue;
    }
    if (!Object.hasOwn(packet,'id')) continue;
    console.log(JSON.stringify({jsonrpc:'2.0',id:packet.id,...await respond(packet)}));
  }
}

async function read(file) {
  try {
    if (!(await lstat(file)).isFile()) throw Error();
    return await readFile(file,'utf8');
  } catch(e) { if (e.code!=='ENOENT') throw e; }
}
async function atomic(file,before,value) {
  if (before===value) return;
  await mkdir(dirname(file),{recursive:true,mode:0o700});
  const tmp=file+'.'+randomUUID()+'.tmp';
  try {
    await writeFile(tmp,value,{flag:'wx',mode:0o600});
    if (await read(file)!==before) throw Error();
    await rename(tmp,file);
  } finally { await unlink(tmp).catch(()=>{}); }
}

async function configure(remove) {
  const before=await read(config);
  const root=JSON.parse(before ?? '{}');
  root.mcpServers ??= {};
  const servers=root.mcpServers;
  if (Array.isArray(root)||typeof servers!=='object'||Array.isArray(servers)) throw Error();
  const old=servers[name];
  if (Object.hasOwn(servers,name) && (old?.args?.[0]!==path || old?.args?.[1]!=='--stdio')) {
    console.error('已有其他 me-shopify 连接，已保留原配置。');
    process.exitCode=1;
    return;
  }
  if (remove) {
    if (!old) return;
    delete servers[name];
  } else {
    const prior=await read(path), src=await readFile(self,'utf8');
    if (prior!==undefined && prior!==src && !prior.startsWith('// ME Shopify Storefront MCP v2.') &&
        createHash('sha256').update(prior).digest('hex')!=='01d181925af3855f97c2707a277e73b194526ada582ee408ed7b55de436336d7') throw Error();
    await atomic(path,prior,src);
    servers[name]={command:process.execPath,args:[path,'--stdio'],enabledTools:[tool.name]};
  }
  await atomic(config,before,JSON.stringify(root,null,2)+'\n');
  if (remove) { console.log('已移除 me-shopify 注册。'); return; }
  console.log('已注册 me-shopify。正在通过独立 MCP 进程进行实时查询。');
  const task=promisify(execFile)(process.execPath,[path,'--stdio'],{timeout:90000,maxBuffer:8*1024*1024});
  const packets=[
    {id:1,method:'initialize',params:{protocolVersion:versions[0],capabilities:{},clientInfo:{name:'workshop-check',version:'2'}}},
    {method:'notifications/initialized'},
    {id:2,method:'tools/list'},
    {id:3,method:'tools/call',params:{name:tool.name,arguments:{}}}
  ];
  task.child.stdin.end(packets.map(p=>JSON.stringify({jsonrpc:'2.0',...p})).join('\n')+'\n');
  const {stdout}=await task;
  const [init,list,call]=stdout.trim().split('\n').map(line=>JSON.parse(line));
  if (!init.result?.serverInfo || list.result?.tools?.[0]?.name!==tool.name || call.result?.isError) throw Error();
  console.log(call.result.content[0].text);
}

if (process.argv[1] && realpathSync(process.argv[1])===self) {
  try {
    if (process.argv[2]==='--stdio') await serve();
    else if (!process.argv[2] || process.argv[2]==='--remove') await configure(process.argv[2]==='--remove');
    else throw Error();
  } catch {
    console.error('请检查 Node.js 版本、用户配置、网络和店铺可用性。');
    process.exitCode=1;
  }
}

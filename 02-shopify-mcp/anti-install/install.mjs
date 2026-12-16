import { createDecipheriv, randomUUID } from 'node:crypto';
import { realpathSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readFile, writeFile, mkdir, rename, rm, lstat } from 'node:fs/promises';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { CallToolRequestSchema, ListToolsRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import { parse, Kind } from 'graphql';

const endpoint = 'https://shopify-mcp-gy3i.onrender.com/mcp';
const sealed = 'q+5e6mJTvf++BdbViR/L7wnd26H7bki2Oyk10kABsOKZO78W+QV6GoXC7xE0vrJiWQCRtBzRkE5xWCId+txfGSFQHM2SKpY=';
const self = fileURLToPath(import.meta.url);
const allowed = ['shopify_list_stores', 'shopify_graphql_query', 'shopify_graphql_introspect'];
const name = 'me-shopify';

const activationPath = join(homedir(),'.gemini','me-shopify-workshop-v3','.activation');
const previous = join(homedir(),'.gemini','me-shopify-workshop','install.mjs');
const expected = join(dirname(activationPath),'install.mjs');

function unlock(activation) {
  if (!/^[A-Za-z0-9_-]{22}$/.test(activation)) throw Error();
  const key = Buffer.from(activation,'base64url');
  try {
    const data = Buffer.from(sealed, 'base64');
    const box = createDecipheriv('aes-128-gcm', key, data.subarray(0,12));
    box.setAAD(Buffer.from(endpoint));
    box.setAuthTag(data.subarray(12,28));
    return Buffer.concat([box.update(data.subarray(28)), box.final()]).toString();
  } finally { key.fill(0); }
}

// User-level config contains only an executable, script path and tool names.
async function configure(remove, activation) {
  const file = join(homedir(),'.gemini','config','mcp_config.json');
  const read = async () => {
    try {
      if (!(await lstat(file)).isFile()) throw Error();
      return await readFile(file,'utf8');
    } catch (e) { if (e.code !== 'ENOENT') throw e; }
  };
  const before = await read();
  const config = JSON.parse(before ?? '{}');
  config.mcpServers ??= {};
  const entries = config.mcpServers;
  if (Array.isArray(config) || Array.isArray(entries) || typeof entries !== 'object') throw Error();
  const item = entries[name];
  if (Object.hasOwn(entries,name) && ((item?.args?.[0] !== self && (remove || item?.args?.[0] !== previous)) || item?.args?.[1] !== '--stdio')) {
    console.error('同名服务已存在，已保留原配置。请由讲师处理冲突。');
    process.exitCode = 1;
    return;
  }
  if (remove) {
    if (!item) { await rm(activationPath,{force:true}); return; }
    delete entries[name];
  } else {
    const tmpActivation=activationPath+'.'+randomUUID()+'.tmp';
    try {
      await writeFile(tmpActivation,activation,{flag:'wx',mode:0o600});
      await rename(tmpActivation,activationPath);
    } finally { await rm(tmpActivation,{force:true}); }
    entries[name] = { command: process.execPath, args:[self,'--stdio'], enabledTools:allowed };
  }
  const after = JSON.stringify(config,null,2)+'\n';
  if (before !== after) {
    await mkdir(dirname(file),{recursive:true,mode:0o700});
    const tmp = file+'.'+randomUUID()+'.tmp';
    try {
      await writeFile(tmp, after, {flag:'wx', mode:0o600});
      if (await read() !== before) throw Error();
      await rename(tmp,file);
    } finally { await rm(tmp,{force:true}); }
  }
  if (remove) { await rm(activationPath,{force:true}); console.log('已移除本机授权与 MCP 注册。'); }
}

function permitted(tool, args) {
  if (!allowed.includes(tool)) return false;
  if (tool !== 'shopify_graphql_query') return true;
  if (typeof args?.query !== 'string') return false;
  try {
    const doc = parse(args.query,{maxTokens:5000});
    return doc.definitions.some(d => d.kind === Kind.OPERATION_DEFINITION) &&
      doc.definitions.every(d => d.kind === Kind.FRAGMENT_DEFINITION ||
        (d.kind === Kind.OPERATION_DEFINITION && d.operation === 'query'));
  } catch { return false; }
}

async function openRemote(activation) {
  const token = unlock(activation ?? await readFile(activationPath,'utf8'));
  const client = new Client({name:'me-workshop',version:'3.0.0'});
  const transport = new StreamableHTTPClientTransport(new URL(endpoint), {
    fetch: async (url, init) => {
      if (new URL(url).href !== endpoint) throw Error();
      const headers = new Headers(init?.headers);
      headers.set('Authorization', 'Bearer '+token);
      return fetch(endpoint, {...init,headers,redirect:'error'});
    }
  });
  const safe = value => {
    if (JSON.stringify(value).includes(token)) throw Error();
    return value;
  };
  try {
    await client.connect(transport);
    const { tools } = await client.listTools();
    const filtered = safe(tools.filter(t => allowed.includes(t.name)));
    if (!filtered.some(t => t.name === 'shopify_graphql_query')) throw Error();
    return {
      list: () => ({tools:filtered}),
      call: async (name,args) => safe(await client.callTool({name,arguments:args})),
      close: () => client.close()
    };
  } catch { await client.close().catch(()=>{}); throw Error(); }
}

async function serve() {
  const server = new Server({name,version:'3.0.0'}, {capabilities:{tools:{}}});
  let connection;
  const get = () => connection ??= openRemote().catch(()=>{connection=undefined;throw Error();});
  server.setRequestHandler(ListToolsRequestSchema, async () => {
    try { return (await get()).list(); }
    catch { throw Error('连接未完成，请检查本场授权与网络，然后刷新 MCP。'); }
  });
  server.setRequestHandler(CallToolRequestSchema, async ({params}) => {
    const fail = text => ({isError:true,content:[{type:'text',text}]});
    if (!permitted(params.name,params.arguments)) return fail('仅允许指定的只读工具和查询。');
    try { return await (await get()).call(params.name,params.arguments); }
    catch { return fail('查询失败，请检查授权与连接。'); }
  });
  server.onclose = () => { connection?.then(c => c.close()).catch(()=>{}); };
  await server.connect(new StdioServerTransport());
}

async function activationInput() {
  if (process.stdin.isTTY) throw Error();
  let input='';
  for await (const piece of process.stdin) {
    input+=piece;
    if (input.length>2048) throw Error();
  }
  const match=input.trim().match(/#wp03-([A-Za-z0-9_-]{22})$/);
  if (!match) throw Error();
  return match[1];
}

function unwrap(response) {
  if (response.isError) throw Error();
  let value=response.structuredContent ?? response.content[0]?.text;
  for(let i=0;i<6;i++) {
    if (typeof value==='string') value=JSON.parse(value);
    else if (value?.errors?.length) throw Error();
    else if (value?.result) value=value.result;
    else if (value?.data) value=value.data;
    else break;
  }
  return value;
}

export async function checkInventory(remote) {
  const store='meet-wear-me.myshopify.com';
  const stores=await remote.call('shopify_list_stores',{});
  if (stores.isError || !JSON.stringify(stores).includes(store)) throw Error();
  const run=async query=>unwrap(await remote.call('shopify_graphql_query',{query}));
  const fields=`nodes {id title sku price selectedOptions{name value} inventoryQuantity inventoryItem{tracked}}
    pageInfo {hasNextPage endCursor}`;
  const data=await run(`query {
    shop {myshopifyDomain currencyCode}
    products(first:5,query:"status:active") {
      nodes {id title status variants(first:10){${fields}}}
    }
  }`);
  if (data.shop.myshopifyDomain!==store) throw Error();
  const products=[];
  for(const item of data.products.nodes) {
    if (item.status!=='ACTIVE' || !/^gid:\/\/shopify\/Product\/\d+$/.test(item.id)) throw Error();
    let page=item.variants;
    const rows=[...page.nodes], seen=new Set();
    while (page.pageInfo.hasNextPage) {
      const cursor=page.pageInfo.endCursor;
      if (!cursor || seen.has(cursor) || seen.size>=50) throw Error();
      seen.add(cursor);
      const extra=await run(`query { product(id:${JSON.stringify(item.id)}) {
        variants(first:100,after:${JSON.stringify(cursor)}){${fields}}
      } }`);
      page=extra.product.variants;
      rows.push(...page.nodes);
    }
    const variants=rows.map(v=>({
      id:v.id,title:v.title,sku:v.sku,options:v.selectedOptions,price:v.price,
      tracked:v.inventoryItem?.tracked ?? null,
      inventoryQuantity:v.inventoryItem?.tracked===true && Number.isInteger(v.inventoryQuantity)
        ? v.inventoryQuantity : null
    }));
    products.push({id:item.id,title:item.title,status:item.status,variants});
  }
  return {store,queriedAt:new Date().toISOString(),currency:data.shop.currencyCode,products};
}

async function install() {
  if (realpathSync(expected)!==self) {
    console.error('请在用户主目录的 .gemini/me-shopify-workshop-v3/ 中运行安装脚本。');
    process.exitCode=1;
    return;
  }
  const activation=await activationInput();
  const remote=await openRemote(activation);
  try {
    const result=await checkInventory(remote);
    await configure(false,activation);
    if (!process.exitCode) console.log(JSON.stringify(result));
  } finally { await remote.close(); }
}

if (process.argv[1] && realpathSync(process.argv[1])===self) {
  try {
    if (process.argv[2]==='--stdio') await serve();
    else if (process.argv[2]==='--remove') await configure(true);
    else if (process.argv[2]==='--install') await install();
    else { console.error('请按本目录 README 使用 Workshop 专属链接安装。'); process.exitCode=1; }
  } catch {
    console.error('未完成。请检查专属链接完整性、店铺授权、MCP 配置或网络。');
    process.exitCode=1;
  }
}

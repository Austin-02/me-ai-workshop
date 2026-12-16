import { createDecipheriv, randomUUID } from 'node:crypto';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { readFile, writeFile, mkdir, rename, rm, lstat } from 'node:fs/promises';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { CallToolRequestSchema, ListToolsRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import { parse, Kind } from 'graphql';

const endpoint = 'https://shopify-mcp-gy3i.onrender.com/mcp';
const sealed = 'MZyhREFU+gJrx4MXUueY5FipSN1+UTqx9yN4QT1viwpdHZeJN7CWLQZXKBUO/lHwkyW6EAbP8vqO5fc31hKrYFhdDbShRAU=';
const self = fileURLToPath(import.meta.url);
const allowed = ['shopify_list_stores', 'shopify_graphql_query', 'shopify_graphql_introspect'];
const name = 'me-shopify';

async function ask() {
  const mac = 'text returned of (display dialog "请讲师输入本场解锁码。请勿输入 Shopify Key。" default answer "" with hidden answer with title "ME Workshop" buttons {"取消", "连接"} default button "连接" cancel button "取消" giving up after 110)';
  const windows = `
    Add-Type -AssemblyName System.Windows.Forms
    $f = New-Object System.Windows.Forms.Form
    $f.Text = 'ME Workshop - instructor unlock code'
    $f.Width = 440; $f.Height = 147; $f.StartPosition = 'CenterScreen'
    $f.TopMost = $true
    $t = New-Object System.Windows.Forms.TextBox
    $t.UseSystemPasswordChar = $true; $t.SetBounds(18,15,384,30)
    $ok = New-Object System.Windows.Forms.Button
    $ok.Text = 'Connect'; $ok.DialogResult = 'OK'; $ok.SetBounds(302,55,100,28)
    $f.AcceptButton = $ok; $f.Controls.AddRange(@($t,$ok))
    if ($f.ShowDialog() -eq 'OK') { [Console]::Write($t.Text) }
    $t.Clear(); $f.Dispose()
  `;
  const [bin, args] = process.platform === 'darwin' ? ['/usr/bin/osascript', ['-e', mac]]
    : process.platform === 'win32' ? [join(process.env.SystemRoot, 'System32/WindowsPowerShell/v1.0/powershell.exe'),
      ['-NoProfile','-NonInteractive','-STA','-Command',windows]]
    : ['/usr/bin/zenity',['--password','--title=ME Workshop - instructor unlock code']];
  const { stdout } = await promisify(execFile)(bin, args, {
    windowsHide: true, timeout: 115000, encoding: 'buffer', maxBuffer: 4096
  });
  try {
    const code = stdout.toString().replace(/[\s-]/g,'');
    if (!/^[0-9a-f]{32}$/i.test(code)) throw Error();
    return Buffer.from(code,'hex');
  } finally { stdout.fill(0); }
}

async function unlock() {
  const key = await ask();
  try {
    const data = Buffer.from(sealed, 'base64');
    const box = createDecipheriv('aes-128-gcm', key, data.subarray(0,12));
    box.setAAD(Buffer.from(endpoint));
    box.setAuthTag(data.subarray(12,28));
    return Buffer.concat([box.update(data.subarray(28)), box.final()]).toString();
  } finally { key.fill(0); }
}

// User-level config contains only an executable, script path and tool names.
async function configure(remove) {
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
  if (Object.hasOwn(entries,name) && (item?.args?.[0] !== self || item?.args?.[1] !== '--stdio')) {
    console.error('同名服务已存在，已保留原配置。请由讲师处理冲突。');
    process.exitCode = 1;
    return;
  }
  if (remove) {
    if (!item) return;
    delete entries[name];
  } else {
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
  console.log(remove ? '已移除本插件，请刷新 MCP。' : '已注册 me-shopify，请刷新 MCP，由讲师在系统弹窗解锁。');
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

async function openRemote() {
  const token = await unlock();
  const client = new Client({name:'me-workshop',version:'1.0.0'});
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
  const server = new Server({name,version:'1.0.0'}, {capabilities:{tools:{}}});
  let connection;
  const get = () => connection ??= openRemote().catch(()=>{connection=undefined;throw Error();});
  server.setRequestHandler(ListToolsRequestSchema, async () => {
    try { return (await get()).list(); }
    catch { throw Error('连接未完成，请检查解锁码、服务授权或网络，然后刷新 MCP。'); }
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

if (resolve(process.argv[1] ?? '') === self) {
  try {
    if (process.argv[2] === '--stdio') await serve();
    else if (!process.argv[2] || process.argv[2] === '--remove') await configure(process.argv[2] === '--remove');
    else throw Error();
  } catch {
    console.error('操作未完成。请检查 Node 版本、配置文件格式及目录权限。');
    process.exitCode=1;
  }
}

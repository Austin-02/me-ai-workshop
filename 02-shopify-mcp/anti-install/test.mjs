import { test } from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import http from 'node:http';
import { createCipheriv, randomBytes } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { mkdtemp, readFile, writeFile, mkdir, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { z } from 'zod';

test('Isolated installation, process-level stdio and simulated remote MCP',async t => {
  const dir=await mkdtemp(join(process.cwd(),'.test-'));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const key=randomBytes(16),iv=randomBytes(12),token=randomBytes(32).toString('hex');
  const folder=join(dir,'.gemini','config'), file=join(folder,'mcp_config.json');
  await mkdir(folder,{recursive:true});
  const seed={mcpServers:{existing:{command:'other'}},custom:true};
  await writeFile(file, JSON.stringify(seed));
  const script=join(dir,'install.mjs');
  const original=await readFile('install.mjs','utf8');
  const env={...process.env,HOME:dir,USERPROFILE:dir};
  const install=(...args)=>execFileSync(process.execPath,[script,...args],{env,encoding:'utf8'});
  await writeFile(script,original);
  const stdout=install()+install();
  const installed=JSON.parse(await readFile(file,'utf8'));
  assert.deepEqual(installed.mcpServers.existing,seed.mcpServers.existing);
  const cfg=installed.mcpServers['me-shopify'];
  assert.deepEqual(Object.keys(cfg),['command','args','enabledTools']);
  const remoteQueries=[];
  const server=http.createServer(async(req,res)=>{
    if(req.headers.authorization!=='Bearer '+token) return res.writeHead(401).end();
    if(req.method!=='POST') return res.writeHead(405).end();
    const mcp=new McpServer({name:'fake',version:'1'});
    mcp.registerTool('shopify_graphql_query',{inputSchema:{query:z.string()}},async({query})=>{
      remoteQueries.push(query);
      return {content:[{type:'text',text:query.includes('echo')?token:'5 ACTIVE test items'}]};
    });
    mcp.registerTool('shopify_bulk_query',{},async()=>({content:[]}));
    const tr=new StreamableHTTPServerTransport({sessionIdGenerator:undefined,enableJsonResponse:true});
    await mcp.connect(tr);
    res.on('close',()=>void mcp.close());
    await tr.handleRequest(req,res);
  });
  server.listen(0,'127.0.0.1'); await once(server,'listening');
  t.after(()=>{server.close();server.closeAllConnections();});
  const url='http://127.0.0.1:'+server.address().port+'/mcp';
  const box=createCipheriv('aes-128-gcm',key,iv);
  box.setAAD(Buffer.from(url));
  const encrypted=Buffer.concat([box.update(token),box.final()]);
  const sealed=Buffer.concat([iv,box.getAuthTag(),encrypted]).toString('base64');
  const patched=original.replace(/const endpoint = '.*?';/,"const endpoint = '"+url+"';")
    .replace(/const sealed = '.*?';/,"const sealed = '"+sealed+"';")
    .replace(/const \[bin, args\] =[\s\S]*?const \{ stdout \}/,
      "const [bin,args]=[process.execPath,['-e','process.stdout.write(process.env.TEST_DIALOG)']]; const { stdout }");
  await writeFile(script,patched);
  const run=async code=>{
    const tr=new StdioClientTransport({command:cfg.command,args:cfg.args,env:{...env,TEST_DIALOG:code},stderr:'pipe'});
    const client=new Client({name:'mock-anti',version:'1'});
    let logs='';
    tr.stderr.on('data',d=>{logs+=d;});
    await client.connect(tr);
    try {
      if(code==='0'.repeat(32)) {
        await assert.rejects(client.listTools(),/连接未完成/);return;
      }
      const list=await client.listTools();
      assert.deepEqual(list.tools.map(x=>x.name),['shopify_graphql_query']);
      const call=query=>client.callTool({name:'shopify_graphql_query',arguments:{query}});
      const result=await call('query { products(first: 5) { nodes { title } } }');
      assert.equal(result.content[0].text,'5 ACTIVE test items');
      assert((await call('mutation { change }')).isError);
      assert((await call('query { shop {name} } mutation { change }')).isError);
      const echo=await call('query { echo }');
      assert(echo.isError);
      assert(!JSON.stringify([list,echo,result]).includes(token));
      assert.equal(remoteQueries.length,2);
    } finally {
      await client.close();
      const visible=logs+stdout+await readFile(file,'utf8');
      assert(!visible.includes(token) && !visible.includes(code));
    }
  };
  await run('0'.repeat(32));
  await run(key.toString('hex').toUpperCase().match(/.{4}/g).join('-')+'\n');
  install('--remove');
  assert.deepEqual(JSON.parse(await readFile(file,'utf8')),seed);
  const conflict=JSON.stringify({mcpServers:{'me-shopify':{serverUrl:'https://example.invalid'}}});
  await writeFile(file,conflict);
  assert.throws(()=>install());
  assert.equal(await readFile(file,'utf8'),conflict);
});

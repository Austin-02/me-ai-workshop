import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { mkdtemp, readFile, writeFile, mkdir, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { catalog } from './install.mjs';

const store='meet-wear-me.myshopify.com';
test('all variant pages, input is only a variable, no other shop',async()=>{
  const page={nodes:[{id:'a'}],pageInfo:{hasNextPage:true,endCursor:'next'}};
  const first={shop:{primaryDomain:{host:store}},products:{nodes:[{id:'p',variants:page}]}};
  const result=await catalog('test-input',async(q,vars)=>{
    assert(!q.includes('test-input'));
    if (vars.query==='test-input') return first;
    assert.deepEqual(vars,{id:'p',after:'next'});
    return {product:{variants:{nodes:[{id:'b'}],pageInfo:{hasNextPage:false}}}};
  });
  assert.equal(result.products[0].variants.length,2);
  await assert.rejects(catalog(null,async()=>({...first,shop:{primaryDomain:{host:'example.invalid'}}})));
  await assert.rejects(catalog(null,async(_,vars)=>vars.id?{product:{variants:page}}:first));
});
test('fresh install, idempotence, real SDK stdio call, removal, scope and conflict',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'me-anti-'));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const folder=join(dir,'.gemini','config'), file=join(folder,'mcp_config.json');
  await mkdir(folder,{recursive:true});
  const seed={mcpServers:{existing:{command:'other'}},custom:true};
  await writeFile(file,JSON.stringify(seed));
  const env={...process.env,HOME:dir,USERPROFILE:dir};
  const install=(...args)=>execFileSync(process.execPath,['install.mjs',...args],{env,encoding:'utf8',stdio:'pipe'});
  const check=JSON.parse(install().trim().split('\n').at(-1));
  assert.equal(check.store,store);
  assert.equal(check.products.length,5);
  for(const p of check.products) {
    assert(p.title && p.variants.length>0);
    for (const v of p.variants) assert(v.price.currencyCode && v.price.amount && v.selectedOptions.length);
  }
  const before=await readFile(file,'utf8');
  install();
  assert.equal(await readFile(file,'utf8'),before);
  const cfg=JSON.parse(before).mcpServers['me-shopify'];
  assert.deepEqual(Object.keys(cfg),['command','args','enabledTools']);
  const tr=new StdioClientTransport({command:cfg.command,args:cfg.args,env,stderr:'pipe'});
  const client=new Client({name:'workshop-test',version:'1'});
  try {
    await client.connect(tr);
    const list=await client.listTools();
    assert.deepEqual(list.tools.map(x=>x.name),['shopify_storefront_products']);
    const result=await client.callTool({name:'shopify_storefront_products',arguments:{query:'handle:'+check.products[0].handle}});
    assert.equal(JSON.parse(result.content[0].text).products[0].id,check.products[0].id);
    await assert.rejects(client.callTool({name:'other',arguments:{}}));
    await assert.rejects(client.callTool({name:'shopify_storefront_products',arguments:{url:'https://example.invalid'}}));
  } finally { await client.close(); }
  install('--remove');
  assert.deepEqual(JSON.parse(await readFile(file,'utf8')),seed);
  const conflict=JSON.stringify({mcpServers:{'me-shopify':{serverUrl:'https://example.invalid'}}});
  await writeFile(file,conflict);
  assert.throws(()=>install());
  assert.equal(await readFile(file,'utf8'),conflict);
});

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { checkInventory } from './install.mjs';

const store='meet-wear-me.myshopify.com';
const tracked={id:'test',price:'12.00',selectedOptions:[{name:'Size',value:'S'}],inventoryItem:{tracked:true}};
function fixture(host=store,repeat=false) {
  const page={nodes:[{...tracked,inventoryQuantity:0}],pageInfo:{hasNextPage:true,endCursor:'next'}};
  const start={shop:{myshopifyDomain:host,currencyCode:'USD'},products:{nodes:[{
    id:'gid://shopify/Product/1',title:'Product',status:'ACTIVE',variants:page
  }]}};
  const next={product:{variants:repeat?page:{
    nodes:[{...tracked,inventoryQuantity:18},{...tracked,inventoryQuantity:-1},
      {...tracked,inventoryQuantity:null},{...tracked,inventoryItem:{tracked:false},inventoryQuantity:0}],
    pageInfo:{hasNextPage:false}
  }}};
  return {call:async(name,args)=>{
    if(name==='shopify_list_stores') return {content:[{type:'text',text:store}]};
    assert.equal(name,'shopify_graphql_query');
    assert.match(args.query,/inventoryQuantity/);
    const isFirst=args.query.includes('status:active');
    if(!isFirst) assert.match(args.query,/after:"next"/);
    return {structuredContent:{result:{data:isFirst?start:next}}};
  }};
}
test('tracked quantities including zero and negative, unknown and untracked stay null', async()=>{
  const report=await checkInventory(fixture());
  assert.deepEqual(report.products[0].variants.map(v=>v.inventoryQuantity),[0,18,-1,null,null]);
  assert.equal(report.currency,'USD');
});
test('reject wrong store, repeated cursor, remote errors and missing store',async()=>{
  await assert.rejects(checkInventory(fixture('other.invalid')));
  await assert.rejects(checkInventory(fixture(store,true)));
  await assert.rejects(checkInventory({call:async()=>({isError:true})}));
  await assert.rejects(checkInventory({call:async()=>({content:[]})}));
});

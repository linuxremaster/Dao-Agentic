// Host Academic Retrieval v0.1. Host-extracted data only; not a native Tracer receipt.
function sha256(text) {
  if (typeof text !== 'string') throw new TypeError('text required');
  const escaped = encodeURIComponent(text);
  const bytes = [];
  for (let i=0;i<escaped.length;i++) {
    if (escaped[i] === '%') { bytes.push(parseInt(escaped.slice(i+1,i+3),16)); i+=2; }
    else bytes.push(escaped.charCodeAt(i));
  }
  const len=bytes.length;
  bytes.push(128);
  while (bytes.length%64!==56) bytes.push(0);
  const hi=Math.floor(len/536870912), lo=(len*8)>>>0;
  for (const x of [hi,lo]) for(let j=24;j>=0;j-=8) bytes.push((x>>>j)&255);
  const k=[0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2];
  let h=[0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19];
  const rr=(x,n)=>(x>>>n)|(x<<(32-n));
  const w=new Uint32Array(64);
  for(let off=0;off<bytes.length;off+=64) {
    for(let i=0;i<16;i++) { const p=off+4*i; w[i]=(bytes[p]<<24)|(bytes[p+1]<<16)|(bytes[p+2]<<8)|bytes[p+3]; }
    for(let i=16;i<64;i++) {const x=w[i-15], y=w[i-2];w[i]=w[i-16]+(rr(x,7)^rr(x,18)^(x>>>3))+w[i-7]+(rr(y,17)^rr(y,19)^(y>>>10));}
    let [a,b,c,d,e,f,g,z]=h;
    for(let i=0;i<64;i++) {
      const t1=(z+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^(~e&g))+k[i]+w[i])>>>0;
      const t2=((rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c)))>>>0;
      z=g;g=f;f=e;e=(d+t1)>>>0;d=c;c=b;b=a;a=(t1+t2)>>>0;
    }
    h=h.map((x,i)=>(x+[a,b,c,d,e,f,g,z][i])>>>0);
  }
  return h.map(x=>x.toString(16).padStart(8,'0')).join('');
}

function validateScholarlyURL(url) {
  const hosts = ['proceedings.iclr.cc','aclanthology.org','openreview.net','arxiv.org','export.arxiv.org','pubmed.ncbi.nlm.nih.gov','pmc.ncbi.nlm.nih.gov','www.ebi.ac.uk','europepmc.org','www.ijcai.org','proceedings.mlr.press','papers.nips.cc','proceedings.neurips.cc'];
  const m=typeof url==='string' && /^https:\/\/([a-z0-9.-]+)(?::443)?(\/[^#\s\\\u0000-\u001f\u007f]*)$/i.exec(url);
  if(!m || !hosts.includes(m[1].toLowerCase())) throw new Error('unsupported scholarly URL');
  return url;
}

async function captureAcademicSource(url, fetchSource) {
  validateScholarlyURL(url);
  if(typeof fetchSource!=='function') throw new TypeError('host retrieval callback required');
  // Bind this callback to the real host tool. Never use a participant-provided result.
  const result=await fetchSource(url);
  const m=result && result.metadata;
  if(!m || result.success===false || result.error || m.statusCode!==200 || m.sourceURL!==url) throw new Error('no matching successful host result');
  const final=validateScholarlyURL(m.url);
  const body=result.markdown;
  if(typeof body!=='string' || !body.trim() || body.length>2000000 || encodeURIComponent(body).replace(/%[0-9A-Fa-f]{2}/g,'x').length>2000000) throw new Error('missing or oversized host-extracted text');
  const receipt={
    format:'host-academic-retrieval/0.1',
    origin:'HOST_CONNECTOR_EXTRACTED_TEXT',
    requested_url:url,
    reported_final_url:final,
    reported_http_status:m.statusCode,
    reported_media_type:typeof m.contentType==='string'?m.contentType:null,
    connector_receipt_id:typeof m.scrapeId==='string'?m.scrapeId:null,
    host_observed_at:new Date().toISOString(),
    content_sha256:sha256(body),
    hash_scope:'UTF8_CONNECTOR_MARKDOWN_NOT_HTTP_BODY',
    semantic_support:'NOT_EVALUATED',
    provider_delivery:'UNKNOWN',
    content:body
  };
  // Ordinary context is an honest fallback, not a v0.6.6 native academic receipt.
  return {receipt,context_block:{id:'host-source:'+sha256(final+'\n'+receipt.content_sha256),role:'external_source',content:JSON.stringify(receipt)}};
}

async function testAdapter() {
  let passed=0;
  function ok(x,msg){if(!x)throw Error(msg);passed++;}
  async function rejects(fn,msg){let rejected=false;try{await fn();}catch(e){rejected=true;}ok(rejected,msg);}
  ok(sha256('')==='e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855','empty hash');
  ok(sha256('abc')==='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad','abc hash');
  const url='https://arxiv.org/abs/synthetic-test';
  let calls=0;
  const data={markdown:'  Synthetic text.\n',metadata:{statusCode:200,sourceURL:url,url,scrapeId:'synthetic-only'}};
  const packet=await captureAcademicSource(url,async u=>{calls++;if(u!==url)throw Error('url mismatch');return data;});
  ok(calls===1,'single retrieval');
  ok(packet.receipt.content===data.markdown,'exact text');
  ok(packet.receipt.content_sha256===sha256(data.markdown),'text hash');
  ok(JSON.parse(packet.context_block.content).content===data.markdown,'block exactness');
  ok(!packet.context_block.id.startsWith('academic:'),'no native origin upgrade');
  ok(packet.receipt.origin==='HOST_CONNECTOR_EXTRACTED_TEXT' && packet.receipt.provider_delivery==='UNKNOWN','bounded claim');
  await rejects(()=>captureAcademicSource('http://arxiv.org/abs/1',async()=>data),'http rejection');
  await rejects(()=>captureAcademicSource('https://arxiv.org@localhost/abs/1',async()=>data),'userinfo rejection');
  await rejects(()=>captureAcademicSource(url,async()=>({...data,metadata:{...data.metadata,url:'https://localhost/a'}})),'redirect boundary');
  await rejects(()=>captureAcademicSource(url,async()=>({...data,metadata:{...data.metadata,sourceURL:'https://arxiv.org/abs/other'}})),'request mismatch');
  await rejects(()=>captureAcademicSource(url,async()=>({...data,metadata:{...data.metadata,statusCode:404}})),'failure status');
  await rejects(()=>captureAcademicSource(url,async()=>({...data,markdown:' '})),'empty source');
  await rejects(()=>captureAcademicSource(url,async()=>({...data,markdown:'x'.repeat(2000001)})),'size limit');
  await rejects(()=>captureAcademicSource(url,async()=>{throw Error('retrieval failed');}),'no fabrication on failure');
  return passed;
}

if (typeof module !== 'undefined') module.exports = {sha256,validateScholarlyURL,captureAcademicSource,testAdapter};

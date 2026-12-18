import test from "node:test";
import assert from "node:assert/strict";
import {buildDraft, BUSINESS_PHONE, INTAKE_HEADER} from "../rattech-site/atendimento/atendimento.mjs";
const valid = {name:"Cliente Fictício",category:"hardware",context:"Notebook",description:"Liga, mas não dá vídeo.",urgency:"soon",consent:true};
test("número comercial confirmado, URL segura e conteúdo legível", () => {
  const {url,message}=buildDraft(valid);
  const u = new URL(url);
  assert.equal(u.hostname,"wa.me");
  assert.equal(u.pathname,"/"+BUSINESS_PHONE);
  assert.equal(BUSINESS_PHONE,"5579996680998");
  assert.equal(u.searchParams.get("text"),message);
  assert.ok(message.startsWith(INTAKE_HEADER+"\n"));
  assert.ok(message.includes("Nome informado: Cliente Fictício"));
});
test("projeto de software é separado de assistência técnica", () => {
  const {message}=buildDraft({...valid,category:"software",description:"Quero um sistema de padaria."});
  assert.ok(message.includes("Sistema, site ou aplicativo"));
  assert.ok(message.includes("Quero um sistema de padaria."));
});
test("rejeita preenchimento sem consentimento, categoria inválida ou descrição curta", () => {
  for (const v of [{consent:false},{category:"__proto__"},{description:"oi"},{name:""}]) {
    assert.throws(()=>buildDraft({...valid,...v}));
  }
});
test("campos não criam cabeçalhos falsos ou URLs alternativas", () => {
  const {message,url}=buildDraft({...valid,name:"Cliente\nServiço: falso",description:"O erro contém &text=outro e ?id=1"});
  assert.equal(message.split("\n").filter(x=>x.startsWith("Serviço:")).length,1);
  assert.equal(new URL(url).searchParams.size,1);
  assert.throws(()=>buildDraft(valid,"https://example.invalid"));
});
test("limites e opcional",()=>{
  assert.throws(()=>buildDraft({...valid,description:"a".repeat(751)}));
  assert.ok(!buildDraft({...valid,context:""}).message.includes("Contexto:"));
});

// F04.0 — HUD da Athena (protótipo). SÓ APRESENTAÇÃO: desenha os quadros calculados pela projeção de
// presença (athena/presenca.py) e guarda estado LOCAL de apresentação (foco do campo, modo discreto,
// avatar oculto, acervo escolhido). Nenhuma regra de estado cognitivo aqui. Sem rede, sem dispositivos.
"use strict";

// ── poses (apresentação): função só da fase/sessão confirmadas, nunca de "sentimento" ──
const POSES = ["neutra", "acolhedora", "foco", "curiosa"];
function poseDe(quadro, campoFocado) {
  if (quadro.sessao === "indisponivel" || quadro.sessao === "desconhecida") return "neutra";
  if (quadro.fase === "refletindo") return "curiosa";
  if (quadro.fase === "processando" || quadro.fase === "enviando") return "foco";
  if (quadro.fase === "respondendo") return "neutra";
  return "acolhedora"; // pronta e sem turno (com ou sem o campo focado)
}

const ROTULO_FASE = {
  ociosa: "Pronta", enviando: "Enviando…", processando: "Processando", refletindo: "Refletindo (sinal do modelo)",
  respondendo: "Respondendo",
};
const ROTULO_SESSAO = { desconhecida: "desconhecida", pronta: "pronta", ocupada: "ocupada (outro turno em curso)",
                        indisponivel: "indisponível" };
const ROTULO_CONCLUSAO = { concluido: "turno concluído", falhou: "turno terminou com erro",
                           desconhecida: "conclusão desconhecida (a conexão caiu)", cancelado: "turno cancelado" };
const ROTULO_OPERACAO = { capturar: "Anotação", esquecer: "Esquecimento", corrigir: "Correção", consultar: "Consulta à memória", "": "Memória" };

// ── avatar original (SVG): ruiva, louros dourados, sardas, toga, eclipse ao fundo ──
const OLHOS = {
  neutra: '<ellipse cx="84" cy="128" rx="7" ry="4.5" fill="#2b1d16"/><ellipse cx="116" cy="128" rx="7" ry="4.5" fill="#2b1d16"/>',
  acolhedora: '<path d="M77 129 q7 -6 14 0" stroke="#2b1d16" stroke-width="3" fill="none" stroke-linecap="round"/>' +
              '<path d="M109 129 q7 -6 14 0" stroke="#2b1d16" stroke-width="3" fill="none" stroke-linecap="round"/>',
  foco: '<path d="M77 129 h14" stroke="#2b1d16" stroke-width="3.5" stroke-linecap="round"/>' +
        '<path d="M109 129 h14" stroke="#2b1d16" stroke-width="3.5" stroke-linecap="round"/>' +
        '<path d="M76 118 l15 3" stroke="#8a3a25" stroke-width="3" stroke-linecap="round"/>' +
        '<path d="M124 118 l-15 3" stroke="#8a3a25" stroke-width="3" stroke-linecap="round"/>',
  curiosa: '<circle cx="84" cy="128" r="5.5" fill="#2b1d16"/><circle cx="116" cy="128" r="5.5" fill="#2b1d16"/>' +
           '<path d="M108 114 q8 -6 16 -1" stroke="#8a3a25" stroke-width="3" fill="none" stroke-linecap="round"/>',
};
const BOCA = {
  neutra: '<path d="M92 156 h16" stroke="#9c4a3a" stroke-width="3" stroke-linecap="round"/>',
  acolhedora: '<path d="M89 153 q11 9 22 0" stroke="#9c4a3a" stroke-width="3" fill="none" stroke-linecap="round"/>',
  foco: '<path d="M94 157 h12" stroke="#9c4a3a" stroke-width="3" stroke-linecap="round"/>',
  curiosa: '<ellipse cx="100" cy="157" rx="4" ry="3.5" fill="#9c4a3a"/>',
};
function svgAvatar(pose) {
  const p = POSES.includes(pose) ? pose : "neutra";
  const folhas = [-50, -32, -14, 14, 32, 50].map(function (a) {
    return '<ellipse cx="' + (100 + a) + '" cy="' + (88 + Math.abs(a) * 0.35) + '" rx="9" ry="4" fill="#d9b45a" transform="rotate(' +
           (a > 0 ? 25 : -25) + ' ' + (100 + a) + ' ' + (88 + Math.abs(a) * 0.35) + ')"/>';
  }).join("");
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 260" aria-hidden="true">' +
    '<rect width="200" height="260" fill="#1d1630"/>' +
    '<circle cx="150" cy="52" r="30" fill="#d9b45a" opacity=".9"/><circle cx="141" cy="47" r="28" fill="#1d1630"/>' + // eclipse
    '<path d="M40 150 C30 90 60 55 100 55 C140 55 170 90 160 150 C168 190 150 215 140 230 L60 230 C50 215 32 190 40 150 Z" fill="#b9472f"/>' + // cabelo
    '<path d="M52 120 c-8 20 -4 45 4 60 M148 120 c8 20 4 45 -4 60" stroke="#8f3422" stroke-width="5" fill="none"/>' + // ondas
    '<ellipse cx="100" cy="135" rx="38" ry="46" fill="#f1cfb4"/>' + // rosto
    folhas +
    '<g fill="#c98a6a">' + [[80, 142], [86, 146], [76, 147], [114, 142], [120, 146], [124, 141]].map(function (c) {
      return '<circle cx="' + c[0] + '" cy="' + c[1] + '" r="1.3"/>'; }).join("") + "</g>" + // sardas
    OLHOS[p] + BOCA[p] +
    '<path d="M40 260 C45 215 70 200 100 200 C130 200 155 215 160 260 Z" fill="#efe8dc"/>' + // toga
    '<path d="M62 220 C80 206 120 206 138 220" stroke="#d9b45a" stroke-width="4" fill="none"/>' +
    "</svg>";
}

// ── acervo local (opcional): o dono escolhe os PNGs; ficam só na memória do navegador (URLs de objeto) ──
const acervo = {};
// Nome com a pose (neutra/acolhedora/foco/curiosa) → aquela pose; imagem sem pose no nome → vale para as poses
// que ficarem sem imagem (uma foto só já troca o avatar inteiro). Mostra o que foi carregado (teste do Gegê, 05/12).
function carregarAcervo(arquivos) {
  const urls = new Set(Object.values(acervo));
  urls.forEach(function (u) { URL.revokeObjectURL(u); });
  Object.keys(acervo).forEach(function (k) { delete acervo[k]; });
  let generica = null;
  Array.from(arquivos).forEach(function (f) {
    if (!/^image\//.test(f.type)) return;
    const nome = f.name.toLowerCase();
    const poses = POSES.filter(function (pose) { return nome.includes(pose); });
    if (!poses.length) { if (!generica) generica = URL.createObjectURL(f); return; }
    const url = URL.createObjectURL(f);
    poses.forEach(function (pose) { if (!acervo[pose]) acervo[pose] = url; });
  });
  if (generica) POSES.forEach(function (pose) { if (!acervo[pose]) acervo[pose] = generica; });
  const mapeadas = POSES.filter(function (p) { return acervo[p]; });
  $("descricao").textContent = mapeadas.length
    ? "Acervo local carregado (só neste navegador; nada foi copiado): " + mapeadas.join(", ") + "."
    : "Nenhuma imagem reconhecida no acervo escolhido.";
}

// ── desenho ──
const $ = function (id) { return document.getElementById(id); };
const local = { campoFocado: false, ultimo: null };
function item(lista, texto, classe) {
  const li = document.createElement("li");
  li.textContent = texto;
  if (classe) li.className = classe;
  lista.appendChild(li);
}
function rotuloMemoria(m) {
  const op = ROTULO_OPERACAO[m.operacao] || "Memória";
  if (m.efetivada) return [op + " confirmada pelo armazém", "ok"];
  if (m.desfecho === "confirmado" && m.motivo === "ja_existia") return [op + ": já estava anotado (nada novo gravado)", "info"];
  if (m.desfecho === "confirmado" && m.operacao === "consultar") return [op + " (leitura; nada foi alterado)", "info"];
  if (m.desfecho === "confirmado") return [op + ": confirmada pelo núcleo", "info"];
  if (m.desfecho === "pendente") return [op + ": não deu para confirmar se valeu", "incerto"];
  if (m.desfecho === "recusado") return [op + " recusada" + (m.motivo ? " (" + m.motivo + ")" : ""), "nao"];
  return [op + ": " + m.desfecho + (m.motivo ? " (" + m.motivo + ")" : ""), "nao"];
}
const NOME_FERRAMENTA = { buscar_web: "Pesquisa" };
function rotuloFerramenta(f) {
  const nome = NOME_FERRAMENTA[f.nome] || ("Ferramenta " + f.nome);
  if (f.desfecho === "confirmado") return [f.nome === "buscar_web" ? "Pesquisa feita (só títulos e trechos)" : nome + ": confirmada", "ok"];
  return [nome + ": " + f.desfecho + (f.motivo ? " (" + f.motivo + ")" : ""), f.desfecho === "pendente" ? "incerto" : "nao"];
}
function desenhar(q) {
  local.ultimo = q;
  const pose = poseDe(q, local.campoFocado);
  const av = $("avatar");
  av.className = "avatar " + q.fase + (q.sessao === "indisponivel" ? " indisponivel" : "");
  av.setAttribute("aria-label", "Avatar da Athena (" + pose + ")");
  if (acervo[pose]) {
    av.replaceChildren();
    const img = document.createElement("img");
    img.src = acervo[pose]; img.alt = "";
    av.appendChild(img);
  } else {
    av.innerHTML = svgAvatar(pose); // modelo constante (sem dados do quadro)
  }
  let fase = ROTULO_FASE[q.fase] || q.fase;
  if (q.fase === "ociosa" && q.sessao === "pronta" && local.campoFocado) fase = "Entrada de texto";
  if (q.fase === "ociosa" && q.sessao !== "pronta") fase = "Aguardando o serviço";   // "Pronta" só confirmada
  if (q.sessao === "indisponivel") fase = "Indisponível";
  $("fase").textContent = fase;
  $("sessao").textContent = "sessão: " + (ROTULO_SESSAO[q.sessao] || q.sessao);
  $("conclusao").textContent = ROTULO_CONCLUSAO[q.conclusao] || "";
  $("conclusao").className = "conclusao " + (q.conclusao || "");

  const caps = $("capacidades"); caps.replaceChildren();
  const c = q.capacidades || {};
  if (!Object.keys(c).length) item(caps, "desconhecidas (sem confirmação do serviço)", "off");
  else {
    item(caps, "Busca: " + ({ desligada: "desligada", laboratorio: "laboratório (rede real bloqueada)", rede_real: "rede real" }[c.busca] || "desconhecida"),
         c.busca === "rede_real" ? "real" : c.busca === "laboratorio" ? "on" : "off");
    item(caps, "Anotar: " + (c.memoria_captura ? "ligado" : "desligado"), c.memoria_captura ? "on" : "off");
    item(caps, "Lembrar na conversa: " + (c.memoria_recuperacao ? "ligado" : "desligado"), c.memoria_recuperacao ? "on" : "off");
    item(caps, "Microfone: " + (c.microfone ? "ligado" : "bloqueado (não implementado)"), c.microfone ? "real" : "off");
    item(caps, "Tela: " + (c.tela ? "capturada" : "bloqueada (sem captura)"), c.tela ? "real" : "off");
  }
  const ops = $("operacoes"); ops.replaceChildren();
  (q.memoria || []).forEach(function (m) { const r = rotuloMemoria(m); item(ops, r[0], r[1]); });
  (q.ferramentas || []).forEach(function (f) { const r = rotuloFerramenta(f); item(ops, r[0], r[1]); });
  (q.sem_desfecho || []).forEach(function (nome) {   // correlação por nome feita na projeção
    item(ops, (NOME_FERRAMENTA[nome] || "Ferramenta " + nome) + " pedida pelo modelo, sem confirmação de que aconteceu", "incerto");
  });
  const fontes = $("fontes"); fontes.replaceChildren();
  (q.fontes || []).forEach(function (f) {
    // Protótipo sem rede (revisão Codex): fonte como TEXTO, sem link clicável; o endereço aparece para conferência.
    const li = document.createElement("li");
    const titulo = document.createElement("div");
    titulo.textContent = f.titulo || f.site;
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = (f.url ? f.url : f.site + " (endereço omitido pela proteção de dados)") +
      (f.consultado_em ? " · consultada em " + f.consultado_em : "") + " · página não aberta";
    li.appendChild(titulo); li.appendChild(meta); fontes.appendChild(li);
  });
  const avisos = $("avisos"); avisos.replaceChildren();
  if (q.recusa === "ocupada") item(avisos, "Mensagem não enviada: outro turno em curso. O texto ficou no campo.");
  (q.avisos || []).forEach(function (t) { item(avisos, t); });
}

// ── F04.1: AO VIVO — WebSocket da MESMA origem (servidor local, login por cookie). Os quadros vêm prontos da
// projeção no servidor; o cliente só deriva o que ele mesmo observa: a própria conexão caiu. ──
let canal = null, espera = 2000;
function conexao(texto) { $("conexao").textContent = texto; }
function aoVivo() {
  document.querySelector(".controles").hidden = true;
  $("campo").placeholder = "Fale com a Athena (Enter envia)";
  $("campo").addEventListener("keydown", function (e) {
    if (e.key !== "Enter" || !canal || canal.readyState !== 1) return;
    const texto = $("campo").value.trim().slice(0, 4000);
    if (!texto) return;
    canal.send(JSON.stringify({ tipo: "mensagem", texto: texto }));
    local.pendente = { texto: texto, turnoAntes: (local.ultimo || {}).turno || "" };   // rascunho fica até o início
  });
  // (foco, discreto, avatar e acervo já foram ligados na inicialização comum)
  const preferencias = document.createElement("div");   // modo discreto/avatar/acervo continuam disponíveis
  preferencias.className = "controles";
  ["discreto", "semavatar", "acervo"].forEach(function (id) { preferencias.appendChild($(id).closest("label")); });
  $("hud").appendChild(preferencias);
  desenhar(QUADRO_VAZIO);
  conectar();
}
const QUADRO_VAZIO = { sessao: "desconhecida", fase: "ociosa", conclusao: "", memoria: [], ferramentas: [],
                       ferramentas_anunciadas: [], sem_desfecho: [], fontes: [], avisos: [], capacidades: {} };
function conectar() {
  conexao("conectando ao serviço local…");
  canal = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  canal.onopen = function () { espera = 2000; conexao(""); canal.send(JSON.stringify({ tipo: "assinar_presenca" })); };
  canal.onmessage = function (e) {
    let msg;
    try { msg = JSON.parse(e.data); } catch (_) { return; }
    if (!(msg && msg.tipo === "presenca" && msg.dado && typeof msg.dado === "object")) return;
    const q = msg.dado;
    // o rascunho só sai do campo quando o serviço CONFIRMA o início de um turno novo
    if (local.pendente && q.turno && q.turno !== local.pendente.turnoAntes && q.fase !== "ociosa") {
      if ($("campo").value.trim() === local.pendente.texto) $("campo").value = "";
      local.pendente = null;
    }
    if (q.recusa === "ocupada") local.pendente = null;   // recusado: o texto continua no campo para reenviar
    desenhar(q);
  };
  canal.onclose = function (e) {
    const q = local.ultimo || QUADRO_VAZIO;
    const emTurno = ["processando", "refletindo", "respondendo"].indexOf(q.fase) >= 0;
    desenhar(Object.assign({}, q, { sessao: "indisponivel", fase: "ociosa", capacidades: {},
                                    conclusao: emTurno ? "desconhecida" : q.conclusao }));
    if (e.code === 1008) { conexao("sem login: entre pela página principal (/) e volte."); return; }
    conexao("conexão perdida; tentando de novo em " + Math.round(espera / 1000) + " s");
    setTimeout(conectar, espera);
    espera = Math.min(espera * 2, 30000);
  };
}

// ── reprodução dos roteiros sintéticos ──
const replays = window.ATHENA_REPLAYS || [];
let atual = 0, passo = 0, relogio = null;
function iniciar(i) {
  parar(); atual = i; passo = 0;
  $("descricao").textContent = replays[i] ? replays[i].descricao : "sem roteiros";
  $("evento").textContent = "";
  desenhar({ sessao: "desconhecida", fase: "ociosa", conclusao: "", memoria: [], ferramentas: [], ferramentas_anunciadas: [],
             fontes: [], avisos: [], capacidades: {} });
}
function avancar() {
  const r = replays[atual];
  if (!r || passo >= r.passos.length) { parar(); return false; }
  const p = r.passos[passo++];
  $("evento").textContent = passo + "/" + r.passos.length + " evento: " + p.evento.tipo + (p.evento.turno ? " (turno " + p.evento.turno + ")" : "");
  desenhar(p.quadro);
  return true;
}
function parar() { if (relogio) { clearInterval(relogio); relogio = null; } $("tocar").textContent = "▶"; }
function tocar() {
  if (relogio) { parar(); return; }
  $("tocar").textContent = "⏸";
  relogio = setInterval(function () { if (!avancar()) parar(); }, 900);
}

document.addEventListener("DOMContentLoaded", function () {
  replays.forEach(function (r, i) {
    const o = document.createElement("option"); o.value = String(i); o.textContent = r.nome; $("roteiro").appendChild(o);
  });
  $("roteiro").addEventListener("change", function (e) { iniciar(Number(e.target.value)); });
  $("tocar").addEventListener("click", tocar);
  $("passo").addEventListener("click", function () { parar(); avancar(); });
  $("reiniciar").addEventListener("click", function () { iniciar(atual); });
  $("discreto").addEventListener("change", function (e) { $("hud").classList.toggle("discreto", e.target.checked); });
  $("semavatar").addEventListener("change", function (e) { $("hud").classList.toggle("sem-avatar", e.target.checked); });
  $("acervo").addEventListener("change", function (e) { carregarAcervo(e.target.files); if (local.ultimo) desenhar(local.ultimo); });
  $("campo").addEventListener("focus", function () { local.campoFocado = true; if (local.ultimo) desenhar(local.ultimo); });
  $("campo").addEventListener("blur", function () { local.campoFocado = false; if (local.ultimo) desenhar(local.ultimo); });
  const params = new URLSearchParams(location.search);
  if (/^https?:$/.test(location.protocol) && !params.has("demo")) { aoVivo(); return; }
  // atalho de demonstração/revisão: hud.html?roteiro=<nome>&passo=<n> (só lê a própria URL)
  const alvo = replays.findIndex(function (r) { return r.nome === params.get("roteiro"); });
  iniciar(alvo >= 0 ? alvo : 0);
  $("roteiro").value = String(alvo >= 0 ? alvo : 0);
  for (let n = Number(params.get("passo")) || 0; n > 0 && avancar(); n--) { /* avança */ }
});

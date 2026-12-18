/* No analytics, network API, local storage or automatic sending. */
export const BUSINESS_PHONE = "5579996680998";
export const INTAKE_HEADER = "RATTECH | Atendimento pelo site";
export const CATEGORIES = Object.freeze({
  hardware: "Assistência técnica / computador",
  software: "Sistema, site ou aplicativo",
  network: "Internet, rede ou Wi-Fi",
  automation: "Automatizar um processo",
  other: "Outro serviço ou dúvida",
});
export const URGENCIES = Object.freeze({
  flexible: "Sem urgência / prazo a combinar",
  soon: "Nos próximos dias",
  urgent: "Atenção o quanto antes",
});
const hints = {
  hardware: ["Equipamento ou modelo (opcional)", "Ex.: notebook Dell Inspiron, Windows 11", "Informe o sintoma, quando começou e o que já tentou. Não envie senhas ou documentos."],
  software: ["Tipo de negócio ou projeto (opcional)", "Ex.: padaria, academia, loja online", "Descreva o processo atual, os usuários e as funções desejadas. Não envie senhas ou documentos."],
  network: ["Local ou equipamento (opcional)", "Ex.: roteador, computador, escritório", "Informe se outros aparelhos também têm dificuldade e quando começou. Não envie senhas de Wi-Fi."],
  automation: ["Processo atual (opcional)", "Ex.: pedidos recebidos por planilha", "Descreva a tarefa repetitiva, a frequência e o resultado desejado. Não envie credenciais."],
  other: ["Equipamento ou contexto (opcional)", "Ex.: computador, negócio, serviço", "Explique seu objetivo. Não envie senhas ou documentos."],
};

function singleLine(value, max) {
  if (typeof value !== "string") throw new TypeError("Campo inválido.");
  const cleaned = value.replace(/[\u0000-\u001f\u007f]/g, " ").trim();
  if (cleaned.length > max) throw new RangeError("Campo longo demais.");
  return cleaned;
}

export function buildDraft(fields, phone = BUSINESS_PHONE) {
  if (!/^55[1-9][0-9]9[0-9]{8}$/.test(phone)) throw new Error("Número de atendimento inválido.");
  const name = singleLine(fields.name, 100);
  const context = singleLine(fields.context || "", 140);
  const description = singleLine(fields.description, 750);
  if (!name || description.length < 10 || !Object.hasOwn(CATEGORIES, fields.category) ||
      !Object.hasOwn(URGENCIES, fields.urgency) || fields.consent !== true) {
    throw new Error("Preencha nome, serviço, descrição e autorização para continuar.");
  }
  const message = [
    INTAKE_HEADER,
    "Nome informado: " + name,
    "Serviço: " + CATEGORIES[fields.category],
    ...(context ? ["Contexto: " + context] : []),
    "Prazo: " + URGENCIES[fields.urgency],
    "Descrição: " + description,
  ].join("\n");
  return {message, url: "https://wa.me/" + phone + "?text=" + encodeURIComponent(message)};
}

if (typeof document !== "undefined") {
  const form = document.getElementById("intake");
  const category = document.getElementById("category");
  const context = document.getElementById("context");
  const note = document.getElementById("hint");
  const error = document.getElementById("error");
  category.addEventListener("change", () => {
    const v = hints[category.value] || hints.other;
    document.getElementById("context-label").textContent = v[0];
    context.placeholder = v[1];
    note.textContent = v[2];
  });
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    error.hidden = true;
    const values = new FormData(form);
    try {
      const draft = buildDraft({
        name: values.get("name"), category: values.get("category"), context: values.get("context"),
        description: values.get("description"), urgency: values.get("urgency"),
        consent: values.get("consent") === "on",
      });
      // No customer data is added to RATTECH's page URL. The draft goes to WhatsApp only on click.
      window.location.assign(draft.url);
    } catch (err) {
      error.textContent = err.message || "Revise os campos antes de continuar.";
      error.hidden = false;
    }
  });
  document.getElementById("fields").disabled = false;
}

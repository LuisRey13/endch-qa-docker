const API = "/api";

const form = document.getElementById("form-pregunta");
const inputPregunta = document.getElementById("input-pregunta");
const selectPerfil = document.getElementById("select-perfil");
const inputSeccion = document.getElementById("input-seccion");
const btnPreguntar = document.getElementById("btn-preguntar");

const resultadoSection = document.getElementById("resultado");
const sinResultadosSection = document.getElementById("sin-resultados");
const avisoConfianza = document.getElementById("aviso-confianza");
const preguntaRelacionadaEl = document.getElementById("pregunta-relacionada");
const metaSeccionEl = document.getElementById("meta-seccion");
const metaPerfilEl = document.getElementById("meta-perfil");
const respuestaTextoEl = document.getElementById("respuesta-texto");

const btnPositivo = document.getElementById("btn-positivo");
const btnNegativo = document.getElementById("btn-negativo");
const feedbackConfirmacion = document.getElementById("feedback-confirmacion");

const panelManual = document.getElementById("panel-manual");
const textareaManual = document.getElementById("textarea-respuesta-manual");
const manualPerfil = document.getElementById("manual-perfil");
const manualSeccion = document.getElementById("manual-seccion");
const btnGuardarManual = document.getElementById("btn-guardar-manual");
const manualConfirmacion = document.getElementById("manual-confirmacion");

const textareaSinResultado = document.getElementById("textarea-sin-resultado");
const btnGuardarSinResultado = document.getElementById("btn-guardar-sin-resultado");
const sinResultadoConfirmacion = document.getElementById("sin-resultado-confirmacion");

let contextoActual = null; // { pregunta_usuario, respuesta, seccion, perfil }

form.addEventListener("submit", async (evento) => {
  evento.preventDefault();

  const pregunta = inputPregunta.value.trim();
  if (!pregunta) return;

  btnPreguntar.disabled = true;
  btnPreguntar.textContent = "Buscando...";

  resetPaneles();

  try {
    const respuesta = await fetch(`${API}/preguntar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pregunta,
        perfil: selectPerfil.value || null,
        seccion: inputSeccion.value.trim() || null,
      }),
    });

    if (!respuesta.ok) throw new Error("Error de red");
    const datos = await respuesta.json();
    mostrarResultado(pregunta, datos);
  } catch (error) {
    console.error(error);
    alert("Ocurrió un problema al consultar el asistente. Intenta de nuevo.");
  } finally {
    btnPreguntar.disabled = false;
    btnPreguntar.textContent = "Preguntar";
  }
});

function resetPaneles() {
  resultadoSection.classList.add("oculto");
  sinResultadosSection.classList.add("oculto");
  avisoConfianza.classList.add("oculto");
  panelManual.classList.add("oculto");
  manualConfirmacion.classList.add("oculto");
  feedbackConfirmacion.classList.add("oculto");
  sinResultadoConfirmacion.classList.add("oculto");
  textareaManual.value = "";
  textareaSinResultado.value = "";
}

function mostrarResultado(preguntaUsuario, datos) {
  if (!datos.resultados || datos.resultados.length === 0) {
    sinResultadosSection.classList.remove("oculto");
    return;
  }

  const principal = datos.resultados[0];

  contextoActual = {
    pregunta_usuario: preguntaUsuario,
    respuesta_mostrada: principal.respuesta,
    seccion: principal.seccion,
    perfil: principal.perfil,
  };

  preguntaRelacionadaEl.textContent = principal.pregunta_relacionada;
  metaSeccionEl.textContent = principal.seccion || "Sin sección";
  metaPerfilEl.textContent = principal.perfil || "Todos";
  respuestaTextoEl.textContent = principal.respuesta;

  if (datos.confianza_baja) {
    avisoConfianza.classList.remove("oculto");
  }

  resultadoSection.classList.remove("oculto");
}

btnPositivo.addEventListener("click", async () => {
  if (!contextoActual) return;
  await enviarFeedback("positiva");
  feedbackConfirmacion.textContent = "¡Gracias! Se reforzó la base de conocimiento.";
  feedbackConfirmacion.classList.remove("oculto");
  panelManual.classList.add("oculto");
});

btnNegativo.addEventListener("click", async () => {
  if (!contextoActual) return;
  await enviarFeedback("negativa");
  feedbackConfirmacion.textContent = "Gracias por avisar. Puedes escribir la respuesta correcta abajo.";
  feedbackConfirmacion.classList.remove("oculto");
  manualSeccion.value = contextoActual.seccion || "";
  panelManual.classList.remove("oculto");
});

async function enviarFeedback(tipo) {
  try {
    await fetch(`${API}/feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pregunta_usuario: contextoActual.pregunta_usuario,
        respuesta_mostrada: contextoActual.respuesta_mostrada,
        seccion: contextoActual.seccion,
        perfil: contextoActual.perfil,
        tipo,
      }),
    });
  } catch (error) {
    console.error(error);
  }
}

btnGuardarManual.addEventListener("click", async () => {
  const texto = textareaManual.value.trim();
  if (!texto || !contextoActual) return;

  btnGuardarManual.disabled = true;
  try {
    await fetch(`${API}/respuesta-manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pregunta: contextoActual.pregunta_usuario,
        respuesta: texto,
        seccion: manualSeccion.value.trim() || "General",
        perfil: manualPerfil.value || "Todos",
      }),
    });
    manualConfirmacion.classList.remove("oculto");
  } catch (error) {
    console.error(error);
    alert("No se pudo guardar tu respuesta. Intenta de nuevo.");
  } finally {
    btnGuardarManual.disabled = false;
  }
});

btnGuardarSinResultado.addEventListener("click", async () => {
  const texto = textareaSinResultado.value.trim();
  const pregunta = inputPregunta.value.trim();
  if (!texto || !pregunta) return;

  btnGuardarSinResultado.disabled = true;
  try {
    await fetch(`${API}/respuesta-manual`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pregunta,
        respuesta: texto,
        seccion: inputSeccion.value.trim() || "General",
        perfil: selectPerfil.value || "Todos",
      }),
    });
    sinResultadoConfirmacion.classList.remove("oculto");
  } catch (error) {
    console.error(error);
    alert("No se pudo guardar tu respuesta. Intenta de nuevo.");
  } finally {
    btnGuardarSinResultado.disabled = false;
  }
});

function escapeHtml(texto) {
  const div = document.createElement("div");
  div.textContent = texto;
  return div.innerHTML;
}

/* ---------------- Exportación admin (botón discreto) ---------------- */

const btnDescargaDiscreto = document.getElementById("btn-descarga-discreto");
const modalAdmin = document.getElementById("modal-admin");
const adminUser = document.getElementById("admin-user");
const adminPass = document.getElementById("admin-pass");
const adminError = document.getElementById("admin-error");
const btnModalCancelar = document.getElementById("btn-modal-cancelar");
const btnModalDescargar = document.getElementById("btn-modal-descargar");

btnDescargaDiscreto.addEventListener("click", () => {
  adminUser.value = "";
  adminPass.value = "";
  adminError.classList.add("oculto");
  modalAdmin.classList.remove("oculto");
});

btnModalCancelar.addEventListener("click", () => {
  modalAdmin.classList.add("oculto");
});

btnModalDescargar.addEventListener("click", async () => {
  const usuario = adminUser.value.trim();
  const password = adminPass.value;
  if (!usuario || !password) return;

  btnModalDescargar.disabled = true;
  adminError.classList.add("oculto");

  try {
    const respuesta = await fetch(`${API}/admin/exportar`, {
      headers: {
        Authorization: "Basic " + btoa(`${usuario}:${password}`),
      },
    });

    if (respuesta.status === 401) {
      adminError.classList.remove("oculto");
      return;
    }
    if (!respuesta.ok) throw new Error("Error al exportar");

    const blob = await respuesta.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `endch_qa_export_${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);

    modalAdmin.classList.add("oculto");
  } catch (error) {
    console.error(error);
    adminError.textContent = "No se pudo descargar el archivo.";
    adminError.classList.remove("oculto");
  } finally {
    btnModalDescargar.disabled = false;
  }
});

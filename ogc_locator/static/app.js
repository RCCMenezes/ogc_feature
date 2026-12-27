const form = document.querySelector("#locator-form");
const selectedCrs = document.querySelector("#selected-crs");
const converted = document.querySelector("#converted");
const place = document.querySelector("#place");
const candidatesPanel = document.querySelector("#tab-candidates");
const ogcPanel = document.querySelector("#tab-ogc");
const jsonPanel = document.querySelector("#tab-json");
const submitButton = form.querySelector("button[type='submit']");
const placeSearch = document.querySelector("#place-search");
const ogcBboxSearch = document.querySelector("#ogc-bbox-search");
const ogcListCollections = document.querySelector("#ogc-list-collections");
const inspectService = document.querySelector("#inspect-service");
const europeDiscovery = document.querySelector("#europe-discovery");
const knownCatalogs = document.querySelector("#known-catalogs");
const placeBbox = document.querySelector("#place-bbox");
const convertData = document.querySelector("#convert-data");
const convertFile = document.querySelector("#convert-file");
const convertCsv = document.querySelector("#convert-csv");
let currentPlace = null;

const map = L.map("map", { zoomControl: true, attributionControl: true }).setView([38.7223, -9.1393], 13);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
}).addTo(map);
let marker = L.marker([38.7223, -9.1393]).addTo(map);
let serviceMapLayer = null;
let serviceFeatureLayer = null;

const beforeMap = makePreviewMap("before-map");
const afterMap = makePreviewMap("after-map");
let beforeLayer = null;
let afterLayer = null;

document.querySelectorAll(".tab").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((tab) => tab.classList.remove("is-active"));
    document.querySelectorAll(".tab-panel").forEach((panel) => panel.classList.remove("is-active"));
    button.classList.add("is-active");
    document.querySelector(`#tab-${button.dataset.tab}`).classList.add("is-active");
    if (button.dataset.tab === "data") {
      setTimeout(() => {
        beforeMap.invalidateSize();
        afterMap.invalidateSize();
      }, 0);
    }
  });
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submitButton.disabled = true;
  selectedCrs.textContent = "A processar...";
  converted.textContent = "-";
  place.textContent = "-";
  candidatesPanel.innerHTML = "";
  ogcPanel.innerHTML = "";
  jsonPanel.textContent = "";

  try {
    const params = new URLSearchParams(new FormData(form));
    if (!form.geocode.checked) {
      params.set("geocode", "false");
    } else {
      params.set("geocode", "true");
    }

    const response = await fetch(`/api/locate?${params.toString()}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao localizar coordenadas.");
    }
    renderResult(payload);
  } catch (error) {
    selectedCrs.textContent = "Erro";
    candidatesPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    submitButton.disabled = false;
  }
});

placeSearch.addEventListener("click", async () => {
  const query = document.querySelector("#place_query").value.trim();
  if (!query) {
    placeBbox.textContent = "Escreva um local para pesquisar.";
    return;
  }

  placeSearch.disabled = true;
  placeBbox.textContent = "A procurar local...";
  try {
    const response = await fetch(`/api/place?q=${encodeURIComponent(query)}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Local nao encontrado.");
    }
    currentPlace = payload;
    document.querySelector("#x").value = payload.lon;
    document.querySelector("#y").value = payload.lat;
    document.querySelector("#source_crs").value = "OGC:CRS84";
    document.querySelector("#context").value = payload.display_name || query;
    const preferred = preferredSuggestion(payload.suggested_crs || []);
    applyFoundCrsOptions(payload.suggested_crs || []);
    if (preferred) {
      ensureSelectOption(document.querySelector("#target_crs"), preferred.code, `${preferred.code} ${preferred.name}`);
      document.querySelector("#target_crs").value = preferred.code;
    }
    renderPlaceBbox(payload);
    renderCrsSuggestions(payload.suggested_crs || []);
    form.requestSubmit();
  } catch (error) {
    placeBbox.innerHTML = `<span class="error">${escapeHtml(error.message)}</span>`;
  } finally {
    placeSearch.disabled = false;
  }
});

ogcBboxSearch.addEventListener("click", async () => {
  if (!currentPlace?.bbox?.values) {
    placeBbox.textContent = "Pesquise primeiro um local com bbox.";
    return;
  }

  const ogcBase = document.querySelector("#ogc_base").value.trim();
  const collection = document.querySelector("#collection").value.trim();
  if (!ogcBase || !collection) {
    ogcPanel.innerHTML = `<p class="error">Indique o serviço de dados e a coleção.</p>`;
    return;
  }

  activateTab("ogc");
  ogcBboxSearch.disabled = true;
  ogcPanel.innerHTML = `<p class="empty">A consultar a bbox no serviço de dados...</p>`;
  try {
    const params = new URLSearchParams({
      ogc_base: ogcBase,
      collection,
      bbox: currentPlace.bbox.values.join(","),
      bbox_crs: currentPlace.bbox.crs,
      target_crs: document.querySelector("#target_crs").value,
      limit: document.querySelector("#limit").value || "20"
    });
    const response = await fetch(`/api/ogc-bbox?${params.toString()}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro na consulta ao serviço.");
    }
    ogcPanel.innerHTML = `
      <div class="candidate">
        <strong>${payload.feature_count ?? 0} feature(s) encontradas pela bbox</strong>
        <span>Coordenadas devolvidas em ${escapeHtml(compactCrs(payload.output_crs))}</span>
        <span>Pedido: ${escapeHtml(payload.request_url)}</span>
      </div>
    `;
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
  } catch (error) {
    ogcPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    ogcBboxSearch.disabled = false;
  }
});

if (ogcListCollections) ogcListCollections.addEventListener("click", async () => {
  const ogcBase = document.querySelector("#ogc_base").value.trim();
  if (!ogcBase) {
    ogcPanel.innerHTML = `<p class="error">Indique primeiro a URL base do serviço.</p>`;
    activateTab("ogc");
    return;
  }

  ogcListCollections.disabled = true;
  ogcPanel.innerHTML = `<p class="empty">A listar camadas...</p>`;
  activateTab("ogc");
  try {
    const response = await fetch(`/api/ogc-collections?ogc_base=${encodeURIComponent(ogcBase)}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao listar camadas.");
    }
    renderCollections(payload);
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
  } catch (error) {
    ogcPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    ogcListCollections.disabled = false;
  }
});

if (inspectService) inspectService.addEventListener("click", async () => {
  const ogcBase = document.querySelector("#ogc_base").value.trim();
  if (!ogcBase) {
    ogcPanel.innerHTML = `<p class="error">Indique primeiro a URL do serviço.</p>`;
    activateTab("ogc");
    return;
  }

  inspectService.disabled = true;
  ogcPanel.innerHTML = `<p class="empty">A verificar conteúdo do serviço...</p>`;
  activateTab("ogc");
  try {
    const collectionsResponse = await fetch(`/api/ogc-collections?ogc_base=${encodeURIComponent(ogcBase)}`);
    const collectionsPayload = await collectionsResponse.json();
    if (collectionsResponse.ok && collectionsPayload.collections) {
      renderCollections(collectionsPayload);
      jsonPanel.textContent = JSON.stringify(collectionsPayload, null, 2);
      return;
    }

    const response = await fetch(`/api/service-capabilities?url=${encodeURIComponent(ogcBase)}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || collectionsPayload.error || "Erro ao verificar serviço.");
    }
    ogcPanel.innerHTML = serviceCapabilitiesMarkup(payload);
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
    bindServiceResourceActions(ogcPanel, payload);
  } catch (error) {
    ogcPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    inspectService.disabled = false;
  }
});

if (knownCatalogs) knownCatalogs.addEventListener("click", async () => {
  knownCatalogs.disabled = true;
  ogcPanel.innerHTML = `<p class="empty">A carregar catalogos conhecidos...</p>`;
  activateTab("ogc");
  try {
    const response = await fetch("/api/known-catalogs");
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao carregar catalogos.");
    }
    renderKnownCatalogs(payload);
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
  } catch (error) {
    ogcPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    knownCatalogs.disabled = false;
  }
});

europeDiscovery.addEventListener("click", async () => {
  const terms = discoveryTerms();
  if (!terms.length) {
    ogcPanel.innerHTML = `<p class="error">Pesquise primeiro um local.</p>`;
    activateTab("ogc");
    return;
  }

  europeDiscovery.disabled = true;
  ogcPanel.innerHTML = `<p class="empty">A procurar serviços...</p>`;
  activateTab("ogc");
  try {
    const countryCode = currentPlace?.address?.country_code || "";
    const discoveryUrl = isEuropeanCountry(countryCode)
      ? `/api/europe-discovery?terms=${encodeURIComponent(terms.join("|"))}&limit=12&country_code=${encodeURIComponent(countryCode)}`
      : `/api/service-discovery?terms=${encodeURIComponent(terms.join("|"))}&country_code=${encodeURIComponent(countryCode)}`;
    const response = await fetch(discoveryUrl);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro na descoberta de serviços.");
    }
    renderServiceDiscovery(payload);
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
  } catch (error) {
    ogcPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    europeDiscovery.disabled = false;
  }
});

function activateTab(name) {
  const button = document.querySelector(`.tab[data-tab="${name}"]`);
  if (button) button.click();
}

convertData.addEventListener("click", async () => {
  const output = document.querySelector("#geojson-output");
  convertData.disabled = true;
  output.textContent = "A converter dados...";
  try {
    const geojson = JSON.parse(document.querySelector("#geojson-input").value);
    const response = await fetch("/api/convert-geojson", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        geojson,
        source_crs: document.querySelector("#data-source-crs").value,
        target_crs: document.querySelector("#data-target-crs").value
      })
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao converter GeoJSON.");
    }
    output.textContent = JSON.stringify(payload, null, 2);
    if (payload.preview) {
      renderPreview(payload.preview.before, payload.preview.after);
    }
  } catch (error) {
    output.textContent = error.message;
  } finally {
    convertData.disabled = false;
  }
});

convertFile.addEventListener("click", async () => {
  const output = document.querySelector("#file-output");
  convertFile.disabled = true;
  output.textContent = "A converter ficheiro...";
  try {
    const upload = document.querySelector("#file-upload").files[0];
    const response = upload
      ? await fetch("/api/upload-convert-file", {
        method: "POST",
        body: multipartPayload({
          file: upload,
          output_name: document.querySelector("#file-output-name").value.trim(),
          source_crs: document.querySelector("#file-source-crs").value.trim(),
          target_crs: document.querySelector("#file-target-crs").value.trim(),
          layer: document.querySelector("#file-layer").value.trim(),
          output_layer: document.querySelector("#file-output-layer").value.trim()
        })
      })
      : await fetch("/api/convert-file", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          input_path: document.querySelector("#file-input-path").value.trim(),
          output_path: document.querySelector("#file-output-path").value.trim(),
          source_crs: document.querySelector("#file-source-crs").value.trim(),
          target_crs: document.querySelector("#file-target-crs").value.trim(),
          layer: document.querySelector("#file-layer").value.trim(),
          output_layer: document.querySelector("#file-output-layer").value.trim()
        })
      });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao converter ficheiro.");
    }
    output.innerHTML = resultMarkup(payload);
    if (payload.preview) {
      renderPreview(payload.preview.before, payload.preview.after);
    }
  } catch (error) {
    output.textContent = error.message;
  } finally {
    convertFile.disabled = false;
  }
});

convertCsv.addEventListener("click", async () => {
  const output = document.querySelector("#csv-output");
  convertCsv.disabled = true;
  output.textContent = "A converter CSV...";
  try {
    const upload = document.querySelector("#csv-upload").files[0];
    const response = upload
      ? await fetch("/api/upload-convert-csv", {
        method: "POST",
        body: multipartPayload({
          file: upload,
        output_name: document.querySelector("#csv-output-name").value.trim(),
        x_column: document.querySelector("#csv-x-column").value.trim(),
        y_column: document.querySelector("#csv-y-column").value.trim(),
        source_crs: document.querySelector("#csv-source-crs").value.trim() || "EPSG:4326",
        target_crs: document.querySelector("#csv-target-crs").value.trim()
      })
      })
      : await fetch("/api/convert-csv", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          input_path: document.querySelector("#csv-input-path").value.trim(),
          output_path: document.querySelector("#csv-output-path").value.trim(),
          x_column: document.querySelector("#csv-x-column").value.trim(),
          y_column: document.querySelector("#csv-y-column").value.trim(),
          source_crs: document.querySelector("#csv-source-crs").value.trim(),
          target_crs: document.querySelector("#csv-target-crs").value.trim()
        })
      });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao converter CSV.");
    }
    output.innerHTML = resultMarkup(payload);
    if (payload.preview) {
      renderPreview(payload.preview.before, payload.preview.after);
    }
  } catch (error) {
    output.textContent = error.message;
  } finally {
    convertCsv.disabled = false;
  }
});

function renderResult(payload) {
  const preferred = preferredSuggestion(currentPlace?.suggested_crs || []);
  selectedCrs.textContent = preferred
    ? `${preferred.code} sugerido`
    : `${compactCrs(payload.crs_detection.selected)} entrada`;
  converted.textContent = `${formatNumber(payload.conversion.x)}, ${formatNumber(payload.conversion.y)}`;
  place.textContent = payload.place?.display_name || payload.place_error || "Sem lugar encontrado";
  jsonPanel.textContent = JSON.stringify(payload, null, 2);

  if (Number.isFinite(payload.wgs84?.lat) && Number.isFinite(payload.wgs84?.lon)) {
    const latLng = [payload.wgs84.lat, payload.wgs84.lon];
    map.setView(latLng, 15);
    marker.setLatLng(latLng);
  }

  if (currentPlace?.suggested_crs?.length) {
    renderCrsSuggestions(currentPlace.suggested_crs);
  } else {
    renderCandidates(payload.crs_detection.candidates || []);
  }
  renderOgc(payload);
}

function renderCandidates(candidates) {
  if (!candidates.length) {
    candidatesPanel.innerHTML = `<p class="empty">Nenhum CRS provavel encontrado.</p>`;
    return;
  }

  const items = candidates.map((candidate) => {
    const pct = Math.round(candidate.confidence * 100);
    return `
      <li class="candidate">
        <strong>${escapeHtml(compactCrs(candidate.crs))}</strong>
        <div class="confidence" aria-label="Confianca ${pct}%"><span style="width: ${pct}%"></span></div>
        <span>${pct}% - ${escapeHtml(candidate.reason)}</span>
      </li>
    `;
  }).join("");

  candidatesPanel.innerHTML = `<ul class="candidate-list">${items}</ul>`;
}

function renderCrsSuggestions(suggestions) {
  if (!Array.isArray(suggestions) || suggestions.length === 0) {
    candidatesPanel.innerHTML = `<p class="empty">Sem sugestoes EPSG para a bbox do local.</p>`;
    return;
  }

  const grouped = groupByCategory(suggestions);
  const groups = Object.entries(grouped).map(([category, items]) => {
    const rows = items.map((item) => {
      const pct = Math.round((item.score || 0) * 100);
      return `
        <li class="candidate">
          <strong>${escapeHtml(item.code)} - ${escapeHtml(item.name)}</strong>
          <div class="confidence" aria-label="Pontuacao ${pct}%"><span style="width: ${Math.min(pct, 100)}%"></span></div>
          <span>${escapeHtml(item.use_case || "")}</span>
          <span>${escapeHtml(item.area_name || "")}</span>
        </li>
      `;
    }).join("");

    return `
      <section class="crs-group">
        <h2>${escapeHtml(categoryLabel(category))}</h2>
        <ul class="candidate-list">${rows}</ul>
      </section>
    `;
  }).join("");

  candidatesPanel.innerHTML = groups;
}

function renderOgc(payload) {
  if (!payload.ogc_features) {
    ogcPanel.innerHTML = `
      <div class="empty-state">
        <strong>Nenhuma consulta de serviço feita ainda</strong>
        <span>Preencha a URL do serviço de dados para consultar camadas disponíveis.</span>
        <span>Depois escolha uma coleção e use "Consultar dados com a bbox do local".</span>
      </div>
    `;
    return;
  }

  const count = payload.ogc_features.feature_count ?? 0;
  const storage = payload.ogc_collection?.storage_crs || "Nao declarado";
  ogcPanel.innerHTML = `
    <div class="candidate">
      <strong>${count} objeto(s) encontrados</strong>
      <span>Storage CRS: ${escapeHtml(String(storage))}</span>
      <span>Pedido: ${escapeHtml(payload.ogc_features.request_url)}</span>
    </div>
  `;
}

function renderCollections(payload) {
  if (payload.type === "service_catalog" || payload.services) {
    renderGeoserviceCatalog(payload);
    return;
  }

  if (!payload.collections?.length) {
    ogcPanel.innerHTML = `<p class="empty">Nenhuma colecao encontrada em /collections.</p>`;
    return;
  }

  const rows = payload.collections.map((collection) => {
    const extent = collection.extent?.spatial?.bbox?.[0];
    return `
      <li class="candidate collection-item">
        <button class="collection-select" type="button" data-collection="${escapeHtml(collection.id || "")}">
          Usar
        </button>
        <button class="collection-inspect" type="button" data-collection="${escapeHtml(collection.id || "")}">
          Ver objetos
        </button>
        <strong>${escapeHtml(collection.id || "sem id")}${collection.title ? ` - ${escapeHtml(collection.title)}` : ""}</strong>
        <span>${escapeHtml(collection.description || "Sem descricao.")}</span>
        <span>Tipo: ${escapeHtml(collection.item_type || "nao declarado")}</span>
        <span>Storage CRS: ${escapeHtml(compactCrs(collection.storage_crs || "nao declarado"))}</span>
        <span>CRS suportados: ${escapeHtml((collection.crs || []).map(compactCrs).join(", ") || "nao declarado")}</span>
        <span>BBox: ${escapeHtml(extent ? extent.map(formatOgcNumber).join(",") : "nao declarada")}</span>
      </li>
    `;
  }).join("");

  ogcPanel.innerHTML = `
    <div class="collection-summary">${payload.count} colecao(oes) em ${escapeHtml(payload.request_url)}</div>
    <ul class="candidate-list">${rows}</ul>
  `;

  ogcPanel.querySelectorAll(".collection-select").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelector("#collection").value = button.dataset.collection || "";
    });
  });

  ogcPanel.querySelectorAll(".collection-inspect").forEach((button) => {
    button.addEventListener("click", () => inspectCollection(button.dataset.collection || ""));
  });
}

function renderServiceDiscovery(payload) {
  if (payload.type === "service_catalog" || payload.services) {
    renderGeoserviceCatalog(payload);
    return;
  }
  renderEuropeanDiscovery(payload);
}

function renderGeoserviceCatalog(payload) {
  const services = payload.services || [];
  if (!services.length) {
    ogcPanel.innerHTML = `
      <div class="empty-state">
        <strong>Nenhum serviço encontrado neste catálogo.</strong>
        <span>Tente termos mais amplos ou indique uma URL diretamente.</span>
      </div>
    `;
    return;
  }

  const rows = services.map((service) => `
    <li class="candidate">
      <button class="service-use" type="button" data-url="${escapeHtml(service.url || "")}">Usar URL</button>
      <strong>${escapeHtml(service.institution || "sem instituição")}</strong>
      <span>${escapeHtml(service.level || "-")} | ${escapeHtml(service.service_type || "-")}</span>
      <code>${escapeHtml(service.url || "")}</code>
    </li>
  `).join("");

  const sourceLabel = {
    local: "JSON local",
    local_fallback: "JSON local, por falha na consulta online",
    online: "consulta online"
  }[payload.source_mode] || "";
  const totalCount = Number(payload.total_count || payload.count || services.length);
  const visibleCount = Number(payload.count || services.length);
  const countLabel = totalCount > visibleCount ? `${visibleCount} de ${totalCount}` : `${visibleCount}`;

  ogcPanel.innerHTML = `
    <div class="collection-summary">
      ${countLabel} serviço(s) encontrados em ${escapeHtml(payload.catalog_name || payload.source_url || payload.request_url || "catálogo")}
      ${sourceLabel ? `<span>Fonte: ${escapeHtml(sourceLabel)}</span>` : ""}
      ${payload.country_filter ? `<span>Filtro por país: ${escapeHtml(String(payload.country_filter).toUpperCase())}</span>` : ""}
      ${payload.filter_terms?.length ? `<span>Termos: ${escapeHtml(payload.filter_terms.join(", "))}</span>` : ""}
      ${totalCount > visibleCount ? `<button id="show-all-services" class="inline-service-action" type="button">Mostrar todos os ${totalCount} serviços</button>` : ""}
    </div>
    <ul class="candidate-list">${rows}</ul>
  `;

  const showAllButton = ogcPanel.querySelector("#show-all-services");
  if (showAllButton) {
    showAllButton.addEventListener("click", async () => {
      showAllButton.disabled = true;
      ogcPanel.innerHTML = `<p class="empty">A carregar todos os serviços INDE...</p>`;
      try {
        const response = await fetch("/api/ogc-collections?ogc_base=https%3A%2F%2Finde.gov.br%2FCatalogoGeoservicos");
        const allPayload = await response.json();
        if (!response.ok) {
          throw new Error(allPayload.error || "Erro ao carregar catálogo completo.");
        }
        allPayload.catalog_name = allPayload.catalog_name || "INDE - Catálogo de Geosserviços";
        renderGeoserviceCatalog(allPayload);
        jsonPanel.textContent = JSON.stringify(allPayload, null, 2);
      } catch (error) {
        ogcPanel.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
      }
    });
  }

  ogcPanel.querySelectorAll(".service-use").forEach((button) => {
    button.addEventListener("click", async () => {
      const url = button.dataset.url || "";
      document.querySelector("#ogc_base").value = url;
      await inspectServiceUrl(url, button);
    });
  });
}

async function inspectServiceUrl(url, button) {
  if (!url) return;
  const target = button.closest(".candidate");
  const oldDetail = target?.querySelector(".service-detail");
  if (oldDetail) oldDetail.remove();

  const detail = document.createElement("div");
  detail.className = "service-detail";
  detail.textContent = "A ler capacidades do serviço...";
  target?.appendChild(detail);

  try {
    const response = await fetch(`/api/service-capabilities?url=${encodeURIComponent(url)}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao ler capacidades.");
    }
    detail.innerHTML = serviceCapabilitiesMarkup(payload);
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
    bindServiceResourceActions(detail, payload);
  } catch (error) {
    detail.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  }
}

function serviceCapabilitiesMarkup(payload) {
  const resources = payload.resources || [];
  const operations = (payload.operations || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  const serviceType = String(payload.service_type || "").toUpperCase();
  const rows = resources.map((resource) => `
    <li class="resource-row">
      <div class="resource-actions">
        ${serviceType === "WMS" ? `<button class="resource-map" type="button" data-name="${escapeHtml(resource.name || "")}">Ver no mapa</button>` : ""}
        ${serviceType === "WFS" ? `<button class="resource-bbox" type="button" data-name="${escapeHtml(resource.name || "")}">Consultar bbox</button>` : ""}
        <button class="resource-use" type="button" data-name="${escapeHtml(resource.name || "")}">Usar nome</button>
      </div>
      <strong>${escapeHtml(resource.name || "-")}</strong>
      ${resource.title ? `<span>${escapeHtml(resource.title)}</span>` : ""}
      ${resource.abstract ? `<small>${escapeHtml(resource.abstract)}</small>` : ""}
      ${resource.crs?.length ? `<code>${escapeHtml(resource.crs.slice(0, 8).join(", "))}</code>` : ""}
    </li>
  `).join("");

  return `
    <div class="service-capabilities">
      <div class="service-summary">
        <strong>${escapeHtml(payload.service_type || "OGC")}</strong>
        <span>${payload.count || 0} ${escapeHtml(payload.resource_label || "recursos")}${payload.truncated ? " (primeiros 200)" : ""}</span>
      </div>
      <ul class="operation-list">${operations}</ul>
      ${resources.length ? `<ul class="resource-list">${rows}</ul>` : `<p class="empty">Nenhum recurso listado no GetCapabilities.</p>`}
    </div>
  `;
}

function bindServiceResourceActions(container, payload) {
  container.querySelectorAll(".resource-use").forEach((resourceButton) => {
    resourceButton.addEventListener("click", () => {
      document.querySelector("#collection").value = resourceButton.dataset.name || "";
    });
  });

  container.querySelectorAll(".resource-map").forEach((resourceButton) => {
    resourceButton.addEventListener("click", () => {
      showWmsLayer(payload.service_url || payload.request_url, resourceButton.dataset.name || "");
    });
  });

  container.querySelectorAll(".resource-bbox").forEach((resourceButton) => {
    resourceButton.addEventListener("click", async () => {
      await queryWfsResourceByBbox(payload.service_url || payload.request_url, resourceButton.dataset.name || "", resourceButton);
    });
  });
}

function showWmsLayer(serviceUrl, layerName) {
  if (!serviceUrl || !layerName) return;
  if (serviceMapLayer) {
    map.removeLayer(serviceMapLayer);
  }
  serviceMapLayer = L.tileLayer.wms(serviceUrl, {
    layers: layerName,
    format: "image/png",
    transparent: true,
    opacity: 0.72
  }).addTo(map);
  document.querySelector("#collection").value = layerName;
  if (currentPlace?.bbox?.values?.length === 4) {
    const [minLon, minLat, maxLon, maxLat] = currentPlace.bbox.values;
    map.fitBounds([[minLat, minLon], [maxLat, maxLon]], { padding: [24, 24] });
  }
}

async function queryWfsResourceByBbox(serviceUrl, typeName, button) {
  if (!currentPlace?.bbox?.values) {
    ogcPanel.insertAdjacentHTML("afterbegin", `<p class="error">Pesquise primeiro um local para ter bbox.</p>`);
    return;
  }
  button.disabled = true;
  const row = button.closest(".resource-row");
  const oldResult = row?.querySelector(".resource-result");
  if (oldResult) oldResult.remove();
  const result = document.createElement("div");
  result.className = "resource-result";
  result.textContent = "A consultar WFS na bbox...";
  row?.appendChild(result);

  try {
    const params = new URLSearchParams({
      url: serviceUrl,
      type_name: typeName,
      bbox: currentPlace.bbox.values.join(","),
      limit: document.querySelector("#limit").value || "50"
    });
    const response = await fetch(`/api/wfs-bbox?${params.toString()}`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao consultar WFS.");
    }
    document.querySelector("#collection").value = typeName;
    result.innerHTML = `
      <strong>${payload.feature_count ?? 0} objeto(s) encontrados</strong>
      <code>${escapeHtml(payload.request_url || "")}</code>
    `;
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
    showFeatureCollectionOnMap(payload.response);
  } catch (error) {
    result.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  } finally {
    button.disabled = false;
  }
}

function showFeatureCollectionOnMap(payload) {
  if (!payload || payload.type !== "FeatureCollection") return;
  if (serviceFeatureLayer) {
    map.removeLayer(serviceFeatureLayer);
  }
  serviceFeatureLayer = L.geoJSON(payload, {
    style: { color: "#e11d48", weight: 2, fillOpacity: 0.16 },
    pointToLayer: (feature, latlng) => L.circleMarker(latlng, { radius: 5, color: "#e11d48", fillOpacity: 0.72 })
  }).addTo(map);
  const bounds = serviceFeatureLayer.getBounds();
  if (bounds.isValid()) {
    map.fitBounds(bounds, { padding: [24, 24], maxZoom: 15 });
  }
}

function renderKnownCatalogs(payload) {
  const catalogs = payload.catalogs || [];
  const countries = payload.countries || [];
  const configuredCountries = countries.filter((country) => country.catalog_count > 0);
  const pendingCountries = countries.filter((country) => country.catalog_count === 0);

  const catalogRows = catalogs.map((catalog) => `
    <li class="candidate">
      <button class="service-use" type="button" data-url="${escapeHtml(catalog.api_url || catalog.url || "")}">Usar</button>
      <strong>${escapeHtml(catalog.country || "-")} - ${escapeHtml(catalog.name || "-")}</strong>
      <span>${escapeHtml(catalog.kind || "-")} | ${escapeHtml(catalog.services || "-")}</span>
      <code>${escapeHtml(catalog.api_url || catalog.url || "")}</code>
      ${catalog.url && catalog.api_url ? `<code>${escapeHtml(catalog.url)}</code>` : ""}
    </li>
  `).join("");

  const countryRows = countries.map((country) => `
    <li>
      <span>${escapeHtml(String(country.country_code || "").toUpperCase())}</span>
      <span>${escapeHtml(country.country || "-")}</span>
      <span>${country.catalog_count ? `${country.catalog_count} catálogo(s)` : "por configurar"}</span>
    </li>
  `).join("");

  ogcPanel.innerHTML = `
    <div class="collection-summary">
      ${payload.count} catalogo(s) configurados.
      <span>${payload.country_count || countries.length} pais(es) ISO listados: ${configuredCountries.length} com catalogo, ${pendingCountries.length} por configurar.</span>
    </div>
    <section class="crs-group">
      <h2>Catalogos configurados</h2>
      <ul class="candidate-list">${catalogRows}</ul>
    </section>
    <section class="crs-group">
      <h2>Todos os paises</h2>
      <ul class="country-list">${countryRows}</ul>
    </section>
  `;

  ogcPanel.querySelectorAll(".service-use").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelector("#ogc_base").value = button.dataset.url || "";
    });
  });
}

function renderEuropeanDiscovery(payload) {
  if (!payload.results?.length) {
    ogcPanel.innerHTML = `
      <div class="empty-state">
        <strong>Nenhum dataset europeu encontrado para estes termos${payload.country_filter ? ` no pais ${escapeHtml(payload.country_filter.toUpperCase())}` : ""}.</strong>
        ${payload.skipped_country ? `<span>${escapeHtml(payload.skipped_country)} resultado(s) de outros paises foram ocultados para evitar falsos positivos.</span>` : ""}
      </div>
    `;
    return;
  }

  const rows = payload.results.map((dataset) => {
    const distributions = (dataset.distributions || []).map((distribution) => `
      <li>
        <strong>${escapeHtml(distribution.service_type || "Outro")}</strong>
        ${escapeHtml(distribution.format || "")}
        <div>${(distribution.urls || []).map((url) => `
          <code>${escapeHtml(url)}</code>
          ${distribution.service_type === "OGC API" ? `<button class="service-use" type="button" data-url="${escapeHtml(url)}">Usar serviço</button>` : ""}
        `).join("")}</div>
      </li>
    `).join("");

    return `
      <li class="candidate">
        <strong>${escapeHtml(dataset.title || "sem titulo")}</strong>
        <span>${escapeHtml(dataset.description || "Sem descricao.")}</span>
        <span>Catalogo: ${escapeHtml(dataset.catalog || "-")} | Pais: ${escapeHtml(dataset.country || "-")}</span>
        <ul class="distribution-list">${distributions}</ul>
      </li>
    `;
  }).join("");

  ogcPanel.innerHTML = `
    <div class="collection-summary">
      ${payload.count} dataset(s) encontrados em data.europa.eu para: ${escapeHtml((payload.terms || []).join(", "))}
      ${payload.country_filter ? `<span>Filtro por pais: ${escapeHtml(payload.country_filter.toUpperCase())}</span>` : ""}
      ${payload.skipped_country ? `<span>${escapeHtml(payload.skipped_country)} resultado(s) de outros paises foram ocultados.</span>` : ""}
    </div>
    <ul class="candidate-list">${rows}</ul>
  `;

  ogcPanel.querySelectorAll(".service-use").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelector("#ogc_base").value = normalizeOgcApiBase(button.dataset.url || "");
    });
  });
}

function normalizeOgcApiBase(url) {
  return url.replace(/\/collections\/?.*$/i, "").replace(/[?].*$/, "").replace(/\/$/, "");
}

function isEuropeanCountry(countryCode) {
  return [
    "at", "be", "bg", "ch", "cy", "cz", "de", "dk", "ee", "el", "es", "fi", "fr", "hr", "hu",
    "ie", "is", "it", "li", "lt", "lu", "lv", "mt", "nl", "no", "pl", "pt", "ro", "se", "si", "sk"
  ].includes(String(countryCode || "").toLowerCase());
}

function discoveryTerms() {
  const terms = new Set();
  const query = document.querySelector("#place_query")?.value.trim();
  if (query) terms.add(query);
  const address = currentPlace?.address || {};
  for (const key of ["town", "city", "municipality", "county", "state", "country"]) {
    if (address[key]) terms.add(address[key]);
  }
  if (currentPlace?.display_name) terms.add(currentPlace.display_name.split(",").slice(0, 3).join(" "));
  return [...terms].slice(0, 6);
}

async function inspectCollection(collectionId) {
  const ogcBase = document.querySelector("#ogc_base").value.trim();
  if (!ogcBase || !collectionId) return;

  document.querySelector("#collection").value = collectionId;
  const target = [...ogcPanel.querySelectorAll(".collection-item")]
    .find((item) => item.querySelector(".collection-inspect")?.dataset.collection === collectionId);
  const oldDetail = target?.querySelector(".collection-detail");
  if (oldDetail) oldDetail.remove();

  const detail = document.createElement("div");
  detail.className = "collection-detail";
  detail.textContent = "A ler amostra de objetos...";
  target?.appendChild(detail);

  try {
    const response = await fetch(`/api/ogc-collection-items?ogc_base=${encodeURIComponent(ogcBase)}&collection=${encodeURIComponent(collectionId)}&limit=10`);
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || "Erro ao ler objetos da colecao.");
    }
    detail.innerHTML = collectionDetailMarkup(payload);
    jsonPanel.textContent = JSON.stringify(payload, null, 2);
  } catch (error) {
    detail.innerHTML = `<p class="error">${escapeHtml(error.message)}</p>`;
  }
}

function collectionDetailMarkup(payload) {
  const properties = payload.properties || [];
  const propertyRows = properties.length
    ? properties.map((property) => `
      <tr>
        <td>${escapeHtml(property.name)}</td>
        <td>${escapeHtml((property.types || []).join(", ") || "-")}</td>
        <td>${escapeHtml((property.examples || []).map(String).join(", ") || "-")}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="3">Sem propriedades na amostra.</td></tr>`;

  return `
    <div class="collection-detail-grid">
      <span>Objetos encontrados: ${escapeHtml(payload.number_matched ?? "nao declarado")}</span>
      <span>Objetos na amostra: ${escapeHtml(payload.sample_size ?? 0)}</span>
      <span>Geometrias: ${escapeHtml((payload.geometry_types || []).join(", ") || "nao declarado")}</span>
      <span>Pedido: ${escapeHtml(payload.request_url)}</span>
    </div>
    <table class="property-table">
      <thead>
        <tr><th>Campo</th><th>Tipo</th><th>Exemplos</th></tr>
      </thead>
      <tbody>${propertyRows}</tbody>
    </table>
  `;
}

function renderPlaceBbox(payload) {
  const values = payload.bbox?.values;
  if (!values) {
    placeBbox.textContent = "Local encontrado, mas sem bbox.";
    return;
  }

  placeBbox.innerHTML = `
    <div class="bbox-section">
      <strong>Local</strong>
      <span>${escapeHtml(payload.display_name)}</span>
    </div>
    <div class="bbox-section">
      <strong>BBox</strong>
      <code>bbox=${values.map(formatOgcNumber).join(",")}</code>
      <code>bbox-crs=${escapeHtml(compactCrs(payload.bbox.crs))}</code>
    </div>
  `;
}

function renderCrsSuggestionLine(suggestions) {
  if (!Array.isArray(suggestions) || suggestions.length === 0) {
    return "sem sugestoes EPSG para a bbox";
  }
  return suggestions.slice(0, 5).map((item) => {
    if (typeof item === "string") return escapeHtml(item);
    return `${escapeHtml(item.code)} (${escapeHtml(item.name)})`;
  }).join(", ");
}

function groupByCategory(items) {
  const order = [
    "national_official",
    "cadastre_engineering",
    "utm",
    "global_regional",
    "web_global",
    "legacy",
    "other_projected"
  ];
  const grouped = {};
  for (const item of items) {
    const key = item.category || "other_projected";
    if (!grouped[key]) grouped[key] = [];
    grouped[key].push(item);
  }
  return Object.fromEntries(
    Object.entries(grouped).sort(([a], [b]) => order.indexOf(a) - order.indexOf(b))
  );
}

function categoryLabel(category) {
  const labels = {
    national_official: "Nacional / oficial",
    cadastre_engineering: "Cadastro / engenharia",
    utm: "UTM",
    global_regional: "Global / regional",
    web_global: "Web / tiles",
    legacy: "Legado / historico",
    other_projected: "Outros projetados"
  };
  return labels[category] || category;
}

function applyFoundCrsOptions(suggestions) {
  if (!Array.isArray(suggestions) || suggestions.length === 0) return;

  const preferred = preferredSuggestion(suggestions);
  const output = outputSuggestion(suggestions, preferred);
  const sorted = sortedSuggestions(suggestions);
  const datalist = document.querySelector("#found-crs-options");

  if (datalist) {
    datalist.innerHTML = sorted.map((item) => (
      `<option value="${escapeHtml(item.code)}">${escapeHtml(item.name)} - ${escapeHtml(categoryLabel(item.category))}</option>`
    )).join("");
  }

  for (const selector of ["#data-source-crs", "#data-target-crs", "#target_crs"]) {
    const select = document.querySelector(selector);
    if (!select) continue;
    for (const item of sorted) {
      ensureSelectOption(select, item.code, `${item.code} ${item.name}`);
    }
  }

  if (preferred) {
    document.querySelector("#data-source-crs").value = preferred.code;
  }

  if (output) {
    document.querySelector("#data-target-crs").value = output.code;
    document.querySelector("#file-target-crs").value = output.code;
    document.querySelector("#csv-target-crs").value = output.code;
  }
}

function preferredSuggestion(suggestions) {
  if (!Array.isArray(suggestions) || suggestions.length === 0) return null;
  return sortedSuggestions(suggestions)[0] || null;
}

function outputSuggestion(suggestions, source) {
  const sorted = sortedSuggestions(suggestions);
  return sorted.find((item) => item.code !== source?.code) || sorted[0] || null;
}

function sortedSuggestions(suggestions) {
  const priority = ["national_official", "cadastre_engineering", "utm", "global_regional", "other_projected", "web_global", "legacy"];
  return [...suggestions].sort((a, b) => {
    const categoryDelta = priority.indexOf(a.category || "other_projected") - priority.indexOf(b.category || "other_projected");
    if (categoryDelta !== 0) return categoryDelta;
    return (b.score || 0) - (a.score || 0);
  });
}

function ensureSelectOption(select, value, label) {
  if (!select || !value) return;
  const exists = [...select.options].some((option) => option.value === value);
  if (!exists) {
    select.add(new Option(label, value));
  }
}

function compactCrs(value) {
  if (!value) return "-";
  return String(value)
    .replace("http://www.opengis.net/def/crs/EPSG/0/", "EPSG:")
    .replace("http://www.opengis.net/def/crs/OGC/1.3/CRS84", "CRS84")
    .replace("OGC:CRS84", "CRS84");
}

function formatNumber(value) {
  return Number(value).toLocaleString("pt-PT", {
    maximumFractionDigits: 8,
    useGrouping: false
  });
}

function formatOgcNumber(value) {
  return Number(value).toFixed(8).replace(/0+$/, "").replace(/\.$/, "");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;"
  })[char]);
}

function multipartPayload(values) {
  const formData = new FormData();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== "") {
      formData.append(key, value);
    }
  });
  return formData;
}

function resultMarkup(payload) {
  const json = escapeHtml(JSON.stringify(payload, null, 2));
  const download = payload.download_url
    ? `<a class="download-link" href="${escapeHtml(payload.download_url)}">Download do ficheiro convertido</a>\n`
    : "";
  return `${download}${json}`;
}

function makePreviewMap(id) {
  const previewMap = L.map(id, { zoomControl: true, attributionControl: true }).setView([38.7223, -9.1393], 6);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(previewMap);
  return previewMap;
}

function renderPreview(beforeGeojson, afterGeojson) {
  beforeMap.invalidateSize();
  afterMap.invalidateSize();

  if (beforeLayer) beforeLayer.remove();
  if (afterLayer) afterLayer.remove();

  beforeLayer = L.geoJSON(beforeGeojson, {
    style: { color: "#b45309", weight: 3 },
    pointToLayer: (feature, latlng) => L.circleMarker(latlng, { radius: 6, color: "#b45309" })
  }).addTo(beforeMap);

  afterLayer = L.geoJSON(afterGeojson, {
    style: { color: "#0f766e", weight: 3 },
    pointToLayer: (feature, latlng) => L.circleMarker(latlng, { radius: 6, color: "#0f766e" })
  }).addTo(afterMap);

  fitLayer(beforeMap, beforeLayer);
  fitLayer(afterMap, afterLayer);
}

function fitLayer(targetMap, layer) {
  const bounds = layer.getBounds();
  if (bounds.isValid()) {
    targetMap.fitBounds(bounds, { padding: [24, 24], maxZoom: 16 });
  }
}

form.requestSubmit();



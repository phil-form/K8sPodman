// Frontend « Boutique » : parle au backend via le préfixe /api (relayé par nginx)
let jeton = null;

const $ = (id) => document.getElementById(id);
const message = (texte) => { $("message").textContent = texte || ""; };

// Appel de l'API ; ajoute le jeton JWT si l'utilisateur est connecté
async function api(methode, chemin, corps) {
  const options = { method: methode, headers: { "Content-Type": "application/json" } };
  if (jeton) options.headers.Authorization = "Bearer " + jeton;
  if (corps) options.body = JSON.stringify(corps);
  const reponse = await fetch("/api" + chemin, options);
  if (!reponse.ok) throw new Error(`${methode} ${chemin} : HTTP ${reponse.status}`);
  const texte = await reponse.text();
  return texte ? JSON.parse(texte) : null;
}

// Liste des articles
async function chargerArticles() {
  try {
    const articles = await api("GET", "/items");
    $("articles").innerHTML = "";
    if (articles.length === 0) $("articles").innerHTML = "<li><em>Aucun article.</em></li>";
    for (const a of articles) {
      const li = document.createElement("li");
      li.textContent = `${a.name} — ${a.price} € ${a.description ? "(" + a.description + ")" : ""}`;
      if (jeton) {
        const bouton = document.createElement("button");
        bouton.textContent = "Au panier";
        bouton.onclick = () => ajouterAuPanier(a.id);
        li.appendChild(bouton);
      }
      $("articles").appendChild(li);
    }
    message("");
  } catch (e) {
    message("Backend injoignable : " + e.message);
  }
}

// Contenu du panier
async function chargerPanier() {
  const panier = await api("GET", "/basket");
  $("lignes").innerHTML = "";
  for (const ligne of (panier && panier.items) || []) {
    const li = document.createElement("li");
    li.textContent = `${ligne.item.name} × ${ligne.quantity}`;
    $("lignes").appendChild(li);
  }
}

async function ajouterAuPanier(id) {
  try {
    const panier = await api("GET", "/basket");
    const ligne = (panier.items || []).find((l) => l.item.id === id);
    await api("PUT", "/basket/add", { id: id, quantity: ligne ? ligne.quantity + 1 : 1 });
    await chargerPanier();
  } catch (e) { message(e.message); }
}

// Connexion / inscription
$("form-compte").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const donnees = Object.fromEntries(new FormData(ev.target));
  try {
    if (ev.submitter.dataset.action === "register") {
      await api("POST", "/users/register",
        { ...donnees, useremail: donnees.username + "@boutique.local", userdescription: "" });
    }
    const r = await api("POST", "/users/login", donnees);
    if (!r.success) throw new Error(r.message);
    jeton = r.token;
    $("etat-compte").textContent = "Connecté : " + donnees.username;
    $("form-article").hidden = false;
    $("panier").hidden = false;
    await chargerArticles();
    await chargerPanier();
  } catch (e) { message("Échec : " + e.message); }
});

// Ajout d'un article (utilisateur connecté)
$("form-article").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const donnees = Object.fromEntries(new FormData(ev.target));
  try {
    await api("POST", "/items", { ...donnees, price: parseInt(donnees.price), quantity: 1 });
    ev.target.reset();
    await chargerArticles();
  } catch (e) { message(e.message); }
});

// Bandeau d'information : version et conteneur qui a servi la page
fetch("/info").then((r) => r.json()).then((i) => {
  $("info").textContent = `${i.service} ${i.version} — servi par ${i.hostname} — backend ${i.backend}`;
}).catch(() => {});

chargerArticles();

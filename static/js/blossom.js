/* Blossom Boutique storefront scripts. Plain JS, no build step. */
(function () {
  "use strict";

  function csrf() {
    var m = document.querySelector('meta[name="csrf-token"]');
    return m ? m.getAttribute("content") : "";
  }

  /* ---- search bar toggle */
  var searchBtn = document.getElementById("searchToggle");
  var searchBar = document.getElementById("searchbar");
  if (searchBtn && searchBar) {
    searchBtn.addEventListener("click", function () {
      searchBar.classList.toggle("open");
      if (searchBar.classList.contains("open")) {
        var input = searchBar.querySelector("input");
        if (input) input.focus();
      }
    });
  }

  /* ---- hero slides */
  var slides = document.querySelectorAll(".hero-slide");
  if (slides.length > 1) {
    var dots = document.querySelectorAll(".hero-dots button");
    var idx = 0;
    var show = function (n) {
      slides[idx].classList.remove("on");
      if (dots[idx]) dots[idx].classList.remove("on");
      idx = n;
      slides[idx].classList.add("on");
      if (dots[idx]) dots[idx].classList.add("on");
    };
    dots.forEach(function (d, i) { d.addEventListener("click", function () { show(i); }); });
    setInterval(function () { show((idx + 1) % slides.length); }, 7000);
  }

  /* ---- wishlist: toggle in place, fall back to normal form post */
  document.addEventListener("submit", function (e) {
    var form = e.target.closest(".wish-form");
    if (!form || !window.fetch) return;
    e.preventDefault();
    fetch(form.action, {
      method: "POST",
      headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest" },
      credentials: "same-origin",
    })
      .then(function (r) {
        if (r.status === 401) {
          return r.json().then(function (d) { window.location.href = d.login + "?next=" + encodeURIComponent(window.location.pathname); return null; });
        }
        return r.json();
      })
      .then(function (d) {
        if (!d) return;
        var btn = form.querySelector(".wish-btn");
        btn.classList.toggle("on", d.wished);
        btn.setAttribute("aria-pressed", d.wished ? "true" : "false");
        document.querySelectorAll("[data-wish-count]").forEach(function (el) {
          el.textContent = d.count;
          el.style.display = d.count ? "" : "none";
        });
      })
      .catch(function () { form.submit(); });
  });

  /* ---- product page: gallery + quantity */
  var main = document.getElementById("pdMainImg");
  document.querySelectorAll(".pd-thumbs button").forEach(function (b) {
    b.addEventListener("click", function () {
      if (main) { main.src = b.dataset.src; main.alt = b.dataset.alt || ""; }
      document.querySelectorAll(".pd-thumbs button").forEach(function (x) { x.classList.remove("on"); });
      b.classList.add("on");
    });
  });
  document.querySelectorAll(".qty").forEach(function (q) {
    var input = q.querySelector("input");
    var max = parseInt(input.getAttribute("max") || "10", 10);
    q.querySelectorAll("button").forEach(function (b) {
      b.addEventListener("click", function () {
        var v = parseInt(input.value || "1", 10) + parseInt(b.dataset.step, 10);
        input.value = Math.max(1, Math.min(max, v));
        if (q.dataset.autosubmit) q.closest("form").submit();
      });
    });
  });

  /* ---- chat assistant */
  var fab = document.getElementById("chatFab");
  var panel = document.getElementById("chatPanel");
  if (fab && panel) {
    var log = document.getElementById("chatLog");
    var form = document.getElementById("chatForm");
    var input = document.getElementById("chatInput");
    var history = [];
    var greeted = false;

    var bubble = function (text, who) {
      var d = document.createElement("div");
      d.className = "msg msg--" + who;
      d.textContent = text;
      log.appendChild(d);
      log.scrollTop = log.scrollHeight;
      return d;
    };
    var cards = function (products) {
      if (!products || !products.length) return;
      var wrap = document.createElement("div");
      wrap.className = "chat-products";
      products.forEach(function (p) {
        var a = document.createElement("a");
        a.href = p.url;
        if (p.image) { var im = document.createElement("img"); im.src = p.image; im.alt = ""; a.appendChild(im); }
        var t = document.createElement("span");
        t.textContent = p.name + " · " + p.price;
        a.appendChild(t);
        wrap.appendChild(a);
      });
      log.appendChild(wrap);
      log.scrollTop = log.scrollHeight;
    };
    var send = function (text) {
      text = text.trim();
      if (!text) return;
      bubble(text, "me");
      history.push({ role: "user", text: text });
      var pending = bubble("…", "bot");
      fetch(panel.dataset.url, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
        credentials: "same-origin",
        body: JSON.stringify({ message: text, history: history.slice(-7, -1) }),
      })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          pending.textContent = d.reply;
          history.push({ role: "bot", text: d.reply });
          cards(d.products);
        })
        .catch(function () { pending.textContent = "Sorry, I'm having trouble right now. Please try the Contact page."; });
    };

    fab.addEventListener("click", function () {
      var open = panel.classList.toggle("open");
      fab.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) {
        if (!greeted) { bubble("Hello! I can help with sizes, delivery, payments, orders, or finding a piece. What are you looking for?", "bot"); greeted = true; }
        input.focus();
      }
    });
    document.getElementById("chatClose").addEventListener("click", function () { panel.classList.remove("open"); });
    form.addEventListener("submit", function (e) { e.preventDefault(); var v = input.value; input.value = ""; send(v); });
    document.querySelectorAll(".chat-suggest button").forEach(function (b) {
      b.addEventListener("click", function () { send(b.textContent); });
    });
  }
})();

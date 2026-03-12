const AppRouter = (() => {
  const routes = {
    user: {
      dashboard: "/user/dashboard",
      history: "/user/history",
      profile: "/user/profile",
      about: "/user/about",
    },
    admin: {
      dashboard: "/admin/dashboard",
      history: "/admin/history",
      profile: "/admin/profile",
      about: "/admin/about",
    },
    shared: {
      about: "/about",
      loading: "/loading",
      logout: "/logout",
      login: "/login",
    },
  };

  function normalizeRole(role) {
    return String(role || "").toLowerCase() === "admin" ? "admin" : "user";
  }

  function routeFor(role, page) {
    const roleRoutes = routes[normalizeRole(role)];
    return roleRoutes[page] || routes.shared[page];
  }

  async function fetchCurrentUser() {
    const res = await fetch("/api/auth/me", {
      headers: { Accept: "application/json" },
      cache: "no-store",
    });

    if (!res.ok) {
      return null;
    }

    const data = await res.json();
    return data.user || null;
  }

  async function requireRole(expectedRole) {
    const user = await fetchCurrentUser();

    if (!user) {
      location.replace(routes.shared.login);
      return null;
    }

    const actualRole = normalizeRole(user.role);
    if (expectedRole && actualRole !== normalizeRole(expectedRole)) {
      location.replace(routeFor(actualRole, "dashboard"));
      return null;
    }

    return user;
  }

  async function requireAuth() {
    const user = await fetchCurrentUser();

    if (!user) {
      location.replace(routes.shared.login);
      return null;
    }

    return user;
  }

  function applyNav(role, ids = {}) {
    const actualRole = normalizeRole(role);
    const mapping = {
      dashboard: routeFor(actualRole, "dashboard"),
      history: routeFor(actualRole, "history"),
      profile: routeFor(actualRole, "profile"),
      about: routeFor(actualRole, "about"),
      logout: routes.shared.logout,
      loading: routes.shared.loading,
    };

    Object.entries(ids).forEach(([key, id]) => {
      if (!id || !mapping[key]) return;
      const el = document.getElementById(id);
      if (!el) return;

      if (el.tagName === "A") {
        el.href = mapping[key];
      } else {
        el.onclick = () => {
          location.href = mapping[key];
        };
      }
    });
  }

  async function redirectLegacy(page) {
    const user = await requireAuth();
    if (!user) return;
    location.replace(routeFor(user.role, page));
  }

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    location.replace(routes.shared.login);
  }

  return {
    routes,
    normalizeRole,
    routeFor,
    fetchCurrentUser,
    requireRole,
    requireAuth,
    applyNav,
    redirectLegacy,
    logout,
  };
})();

window.AppRouter = AppRouter;

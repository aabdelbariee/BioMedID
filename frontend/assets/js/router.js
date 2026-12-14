const routes = new Map();
let activeRoute = '';
const listeners = new Set();

export function registerRoutes(entries) {
  Object.entries(entries).forEach(([name, config]) => routes.set(name, config));
}

export function routeNames() {
  return [...routes.keys()];
}

export function currentRoute() {
  const requested = window.location.hash.replace(/^#/, '') || 'accueil';
  return routes.has(requested) ? requested : 'accueil';
}

export function navigate(name) {
  const target = routes.has(name) ? name : 'accueil';
  if (window.location.hash === `#${target}`) {
    emit(target);
  } else {
    window.location.hash = target;
  }
}

function emit(name = currentRoute()) {
  activeRoute = name;
  listeners.forEach((listener) => listener(name, routes.get(name)));
}

export function onRouteChange(listener) {
  listeners.add(listener);
  const handler = () => emit();
  window.addEventListener('hashchange', handler);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('hashchange', handler);
  };
}

export function startRouter() {
  emit(currentRoute());
  return activeRoute;
}

// Privacy-first Matomo analytics integration.
//
// Matomo is configured to keep personally identifiable information (PII) out of
// all tracking data:
//   - tracking cookies are disabled so no client-side identifiers are stored
//   - the browser's "Do Not Track" preference is respected
//   - no user ids are ever sent to Matomo
//   - URLs are masked so record identifiers (e.g. /clients/123) are never
//     tracked, only the shape of the route (e.g. /clients/:id)

type MatomoCommand = (string | number | boolean)[];

declare global {
  interface Window {
    _paq?: MatomoCommand[];
  }
}

// Matches a numeric path segment, e.g. the "123" in "/clients/123". These are
// record identifiers that can be linked back to an individual, so they must not
// be sent as tracking data.
const NUMERIC_PATH_SEGMENT = /\/\d+(?=\/|$)/g;

export function maskPii(path: string): string {
  return path.replace(NUMERIC_PATH_SEGMENT, "/:id");
}

function getQueue(): MatomoCommand[] {
  window._paq = window._paq || [];
  return window._paq;
}

function isEnabled(): boolean {
  return Boolean(
    process.env.REACT_APP_MATOMO_URL && process.env.REACT_APP_MATOMO_SITE_ID
  );
}

let initialised = false;

export function initMatomo(): boolean {
  if (initialised || !isEnabled()) {
    return false;
  }

  const url = process.env.REACT_APP_MATOMO_URL as string;
  const siteId = process.env.REACT_APP_MATOMO_SITE_ID as string;
  const baseUrl = url.endsWith("/") ? url : `${url}/`;

  const paq = getQueue();

  // Privacy configuration: exclude PII from all tracking data.
  paq.push(["disableCookies"]);
  paq.push(["setDoNotTrack", true]);
  paq.push(["setSecureCookie", true]);

  paq.push(["setTrackerUrl", `${baseUrl}matomo.php`]);
  paq.push(["setSiteId", siteId]);

  const script = document.createElement("script");
  script.async = true;
  script.src = `${baseUrl}matomo.js`;
  document.head.appendChild(script);

  initialised = true;
  return true;
}

export function trackPageView(path: string): void {
  if (!isEnabled()) {
    return;
  }

  const paq = getQueue();
  paq.push(["setCustomUrl", maskPii(path)]);
  paq.push(["trackPageView"]);
}

import { useEffect } from 'react';
import { Bank } from './bank/Bank';
import { Console } from './console/Console';
import { navigate, useLocation } from './lib/router';
import { Phone } from './phone/Phone';
import { Results } from './results/Results';
import { Volunteer } from './volunteer/Volunteer';

export function App() {
  const { path } = useLocation();
  useEffect(() => { if (path === '/') navigate('/console', true); }, [path]);
  if (path === '/bank') return <Bank />;
  if (path === '/phone') return <Phone />;
  if (path === '/results') return <Results />;
  if (path === '/volunteer') return <Volunteer />;
  if (path === '/console' || path === '/') return <Console />;
  return (
    <main style={{ padding: 32 }}>
      <h1>Page not found</h1>
      <p><a href="/console">Go to the console</a></p>
    </main>
  );
}

import { Title } from "@solidjs/meta";
import { Loading } from "solid-js";
import { paths, Router } from "./router";
import "./App.css";
import { DataLayerProvider } from "./datalayer";

// The app root: the router and the site-wide layout live here. Pages are
// the modules under src/routes.
export default function App() {
  return (
    <Router>
      {(props) => (
        <>
          <Title>Solid App</Title>
          <nav>
            <a href={paths.location}>Location</a>
            <a href={paths.staff}>Staff</a>
          </nav>
          <DataLayerProvider>
            <Loading fallback={<main>Loading…</main>}>{props.children}</Loading>
          </DataLayerProvider>
        </>
      )}
    </Router>
  );
}

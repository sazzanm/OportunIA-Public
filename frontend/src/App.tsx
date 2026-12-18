import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "@/components/layout/AppShell";
import { BuyersPage } from "@/pages/BuyersPage";
import { CalculatorPage } from "@/pages/CalculatorPage";
import { CalendarPage } from "@/pages/CalendarPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DocumentsPage } from "@/pages/DocumentsPage";
import { FavoritesPage } from "@/pages/FavoritesPage";
import { KeywordsPage } from "@/pages/KeywordsPage";
import { MarketIntelligencePage } from "@/pages/MarketIntelligencePage";
import { OpportunityDetailPage } from "@/pages/OpportunityDetailPage";
import { RadarPage } from "@/pages/RadarPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { SubmissionsPage } from "@/pages/SubmissionsPage";
import { SuppliersPage } from "@/pages/SuppliersPage";
import { ZeroCapitalPage } from "@/pages/ZeroCapitalPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      retry: 1,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppShell>
          <Routes>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/radar" element={<RadarPage />} />
            <Route
              path="/compra-agil"
              element={
                <RadarPage
                  forcedMechanism="compra_agil"
                  pageTitle="Compra Ágil (API V2)"
                />
              }
            />
            <Route
              path="/licitaciones"
              element={
                <RadarPage
                  forcedMechanism="licitacion"
                  pageTitle="Licitaciones (API V1)"
                />
              }
            />
            <Route path="/sin-capital" element={<ZeroCapitalPage />} />
            <Route path="/favoritos" element={<FavoritesPage />} />
            <Route path="/palabras-clave" element={<KeywordsPage />} />
            <Route path="/oportunidades/:id" element={<OpportunityDetailPage />} />
            <Route path="/configuracion" element={<SettingsPage />} />

            {/* Hito 3 — Seguimiento y Mercado */}
            <Route path="/postulaciones" element={<SubmissionsPage />} />
            <Route path="/calendario" element={<CalendarPage />} />
            <Route path="/inteligencia-mercado" element={<MarketIntelligencePage />} />
            <Route path="/compradores" element={<BuyersPage />} />
            <Route path="/proveedores" element={<SuppliersPage />} />
            <Route path="/calculadora" element={<CalculatorPage />} />
            <Route path="/documentos" element={<DocumentsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AppShell>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
export default App;

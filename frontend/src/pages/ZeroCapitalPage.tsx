import { Coins } from "lucide-react";

import { CapitalStatusBadge, Card } from "@/components/ui/primitives";
import { RadarPage } from "@/pages/RadarPage";

export function ZeroCapitalPage() {
  return (
    <div className="space-y-5">
      <Card className="border-emerald-200 bg-emerald-50/40 p-4 dark:border-emerald-900/60 dark:bg-emerald-950/20">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-emerald-600 text-white">
              <Coins className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-ink">
                Regla estricta de liquidez: Capital $0 CLP
              </h2>
              <p className="mt-0.5 text-xs text-muted">
                Solo se priorizan oportunidades ejecutables sin compra previa de mercadería,
                materiales ni garantías pagadas por adelantado.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <CapitalStatusBadge status="verde" />
            <CapitalStatusBadge status="amarillo" />
            <CapitalStatusBadge status="rojo" />
          </div>
        </div>
      </Card>

      <RadarPage
        initialCapitalZeroOnly
        pageTitle="Filtro estricto Capital $0"
        pageDescription="Oportunidades verificadas para ejecutar con $0 de capital previo, ordenadas por compatibilidad."
      />
    </div>
  );
}

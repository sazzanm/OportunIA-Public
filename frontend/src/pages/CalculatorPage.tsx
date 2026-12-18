import { useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Calculator,
  Car,
  Info,
  Package,
  Receipt,
  Save,
  Trash2,
} from "lucide-react";

import { api } from "@/services/api";
import type { ResaleQuote } from "@/types/api";
import { formatCLP, formatDateCL } from "@/utils/format";
import { Badge, Button, Card, Input, Select, cn } from "@/components/ui/primitives";

type CalcTab = "offer" | "travel" | "resale";

const TRAVEL_ZONES: Array<{
  id: string;
  label: string;
  description: string;
  roundTripKm: number;
  tollsClp: number;
  parkingClp: number;
}> = [
  {
    id: "zona1",
    label: "Zona 1 · Rancagua local",
    description: "Radio urbano y sectores cercanos de Rancagua",
    roundTripKm: 12,
    tollsClp: 0,
    parkingClp: 0,
  },
  {
    id: "zona2",
    label: "Zona 2 · Comunas cercanas",
    description: "Machalí, Olivar, Rengo (~20–25 km por tramo)",
    roundTripKm: 44,
    tollsClp: 2400,
    parkingClp: 2000,
  },
  {
    id: "zona3",
    label: "Zona 3 · San Vicente / San Fernando",
    description: "San Vicente de Tagua Tagua, San Fernando, Chimbarongo",
    roundTripKm: 72,
    tollsClp: 3600,
    parkingClp: 1500,
  },
  {
    id: "zona4",
    label: "Zona 4 · Santiago / RM",
    description: "Región Metropolitana vía Ruta 5 Sur (~100 km por tramo)",
    roundTripKm: 205,
    tollsClp: 6800,
    parkingClp: 6000,
  },
];

export function CalculatorPage() {
  const [activeTab, setActiveTab] = useState<CalcTab>("offer");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-ink">
          Calculadora financiera, traslados y reventa
        </h1>
        <p className="text-sm text-muted">
          Simulación tributaria SII, costos de traslado desde Rancagua y evaluación de reventa tecnológica sin comprometer capital.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        <Button
          size="sm"
          variant={activeTab === "offer" ? "primary" : "outline"}
          onClick={() => setActiveTab("offer")}
        >
          <Receipt className="h-3.5 w-3.5" />
          Oferta y Honorarios / Factura
        </Button>
        <Button
          size="sm"
          variant={activeTab === "travel" ? "primary" : "outline"}
          onClick={() => setActiveTab("travel")}
        >
          <Car className="h-3.5 w-3.5" />
          Traslados desde Rancagua
        </Button>
        <Button
          size="sm"
          variant={activeTab === "resale" ? "primary" : "outline"}
          onClick={() => setActiveTab("resale")}
        >
          <Package className="h-3.5 w-3.5" />
          Reventa de Equipamiento Tecnológico
        </Button>
      </div>

      {activeTab === "offer" ? (
        <OfferTaxCalculator />
      ) : activeTab === "travel" ? (
        <TravelCalculator />
      ) : (
        <ResaleCalculator />
      )}
    </div>
  );
}

function OfferTaxCalculator() {
  const settingsQuery = useQuery({
    queryKey: ["settings"],
    queryFn: api.getSettings,
  });

  const rates = settingsQuery.data?.honorarios_retention_rates ?? {
    "2026": "15.25",
    "2027": "16.00",
    "2028": "17.00",
  };
  const availableYears = Object.keys(rates).sort();
  const [docType, setDocType] = useState<"boleta_honorarios" | "factura_afecta" | "factura_exenta">(
    "boleta_honorarios"
  );
  const [taxYear, setTaxYear] = useState<string>("2026");
  const [offerAmount, setOfferAmount] = useState<number>(850000);
  const [directCosts, setDirectCosts] = useState<number>(50000);
  const [estimatedHours, setEstimatedHours] = useState<number>(24);
  const [paymentDays, setPaymentDays] = useState<number>(30);

  const selectedYear = rates[taxYear] ? taxYear : (availableYears[0] ?? "2026");
  const retentionPct = Number(rates[selectedYear] ?? "15.25") || 15.25;

  const calc = useMemo(() => {
    const gross = Math.max(0, offerAmount);
    const costs = Math.max(0, directCosts);
    const hours = Math.max(1, estimatedHours);

    let netOffer = gross;
    let ivaAmount = 0;
    let retentionAmount = 0;
    let netCashReceived = gross;

    if (docType === "boleta_honorarios") {
      retentionAmount = Math.round(gross * (retentionPct / 100));
      netCashReceived = gross - retentionAmount;
    } else if (docType === "factura_afecta") {
      // Monto ingresado interpretado como Neto; Total factura = Neto * 1.19
      netOffer = gross;
      ivaAmount = Math.round(netOffer * 0.19);
      netCashReceived = netOffer; // IVA se entera al SII
    } else {
      netOffer = gross;
      netCashReceived = gross;
    }

    const totalBilled = docType === "factura_afecta" ? netOffer + ivaAmount : gross;
    const profit = netCashReceived - costs;
    const effectiveHourly = Math.round(profit / hours);
    // Capital de trabajo: costos directos adelantados cuando pago supera 0 días
    const workingCapitalNeeded = paymentDays > 0 ? costs : 0;

    return {
      gross,
      netOffer,
      ivaAmount,
      totalBilled,
      retentionAmount,
      netCashReceived,
      profit,
      effectiveHourly,
      workingCapitalNeeded,
    };
  }, [offerAmount, directCosts, estimatedHours, paymentDays, docType, retentionPct]);

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      <Card className="p-5 space-y-4 lg:col-span-2">
        <h2 className="text-sm font-semibold text-ink">Parámetros de la oferta</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">Documento tributario</label>
            <Select
              value={docType}
              onChange={(e) =>
                setDocType(
                  e.target.value as "boleta_honorarios" | "factura_afecta" | "factura_exenta"
                )
              }
            >
              <option value="boleta_honorarios">Boleta de Honorarios (2ª Categoría)</option>
              <option value="factura_afecta">Factura Electrónica Afecta (+19% IVA)</option>
              <option value="factura_exenta">Factura Electrónica Exenta</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">
              Año tributario retención SII
            </label>
            <Select
              value={selectedYear}
              onChange={(e) => setTaxYear(e.target.value)}
              disabled={docType !== "boleta_honorarios"}
            >
              {availableYears.map((yr) => (
                <option key={yr} value={yr}>
                  {yr} — Retención {rates[yr]}%
                </option>
              ))}
            </Select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">
              {docType === "factura_afecta" ? "Monto neto ofertado (CLP)" : "Monto bruto ofertado (CLP)"}
            </label>
            <Input
              type="number"
              className="tabular-nums"
              value={offerAmount}
              onChange={(e) => setOfferAmount(Number(e.target.value) || 0)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">
              Costos directos / traslados / insumos (CLP)
            </label>
            <Input
              type="number"
              className="tabular-nums"
              value={directCosts}
              onChange={(e) => setDirectCosts(Number(e.target.value) || 0)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">Horas estimadas</label>
            <Input
              type="number"
              min={1}
              className="tabular-nums"
              value={estimatedHours}
              onChange={(e) => setEstimatedHours(Number(e.target.value) || 1)}
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-muted">Plazo de pago (días)</label>
            <Input
              type="number"
              min={0}
              className="tabular-nums"
              value={paymentDays}
              onChange={(e) => setPaymentDays(Number(e.target.value) || 0)}
            />
          </div>
        </div>
      </Card>

      <Card className="p-5 space-y-4">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
          <Calculator className="h-4 w-4 text-blue-600" />
          Resultado financiero neto
        </h2>
        <dl className="space-y-2.5 text-xs">
          <div className="flex justify-between gap-2">
            <dt className="text-muted">Monto bruto / neto base:</dt>
            <dd className="font-semibold text-ink tabular-nums">{formatCLP(calc.gross)}</dd>
          </div>
          {docType === "boleta_honorarios" ? (
            <div className="flex justify-between gap-2">
              <dt className="text-muted tabular-nums">Retención SII ({retentionPct}%):</dt>
              <dd className="font-semibold text-amber-700 dark:text-amber-400 tabular-nums">
                -{formatCLP(calc.retentionAmount)}
              </dd>
            </div>
          ) : null}
          {docType === "factura_afecta" ? (
            <>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">IVA débito (19%):</dt>
                <dd className="font-semibold text-ink tabular-nums">+{formatCLP(calc.ivaAmount)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Total documento a emitir:</dt>
                <dd className="font-semibold text-ink tabular-nums">{formatCLP(calc.totalBilled)}</dd>
              </div>
            </>
          ) : null}
          <div className="flex justify-between gap-2 border-t border-border pt-2">
            <dt className="text-muted">Líquido recibido en cuenta:</dt>
            <dd className="font-bold text-ink tabular-nums">{formatCLP(calc.netCashReceived)}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted">Margen neto tras costos:</dt>
            <dd
              className={cn(
                "font-bold tabular-nums",
                calc.profit >= 0 ? "text-emerald-700 dark:text-emerald-400" : "text-red-600"
              )}
            >
              {formatCLP(calc.profit)}
            </dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="text-muted">Valor hora efectivo:</dt>
            <dd className="font-bold text-blue-700 dark:text-blue-400 tabular-nums">
              {formatCLP(calc.effectiveHourly)}/h
            </dd>
          </div>
          <div className="flex justify-between gap-2 border-t border-border pt-2">
            <dt className="text-muted">Capital de trabajo requerido:</dt>
            <dd className="font-bold text-ink tabular-nums">
              {formatCLP(calc.workingCapitalNeeded)}
            </dd>
          </div>
        </dl>
      </Card>
    </div>
  );
}

function TravelCalculator() {
  const [selectedZone, setSelectedZone] = useState("zona2");
  const [roundTripKm, setRoundTripKm] = useState(44);
  const [kmPerLiter, setKmPerLiter] = useState(12);
  const [fuelPriceClp, setFuelPriceClp] = useState(1350);
  const [tollsPerVisit, setTollsPerVisit] = useState(2400);
  const [parkingPerVisit, setParkingPerVisit] = useState(2000);
  const [visitsCount, setVisitsCount] = useState(2);

  const applyZone = (zoneId: string) => {
    setSelectedZone(zoneId);
    const z = TRAVEL_ZONES.find((item) => item.id === zoneId);
    if (z) {
      setRoundTripKm(z.roundTripKm);
      setTollsPerVisit(z.tollsClp);
      setParkingPerVisit(z.parkingClp);
    }
  };

  const calc = useMemo(() => {
    const km = Math.max(0, roundTripKm);
    const eff = Math.max(1, kmPerLiter);
    const price = Math.max(0, fuelPriceClp);
    const tolls = Math.max(0, tollsPerVisit);
    const parking = Math.max(0, parkingPerVisit);
    const visits = Math.max(1, visitsCount);

    const fuelPerVisit = Math.round((km / eff) * price);
    const costPerVisit = fuelPerVisit + tolls + parking;
    const totalCost = costPerVisit * visits;
    const totalKm = km * visits;
    const costPerKm = totalKm > 0 ? Math.round(totalCost / totalKm) : 0;

    return { fuelPerVisit, costPerVisit, totalCost, totalKm, costPerKm };
  }, [roundTripKm, kmPerLiter, fuelPriceClp, tollsPerVisit, parkingPerVisit, visitsCount]);

  return (
    <div className="space-y-4">
      <div className="flex items-start gap-2.5 rounded-xl border border-blue-200 bg-blue-50/70 px-4 py-3 text-xs text-blue-950 dark:border-blue-900 dark:bg-blue-950/30 dark:text-blue-200">
        <Info className="h-4 w-4 shrink-0 mt-0.5 text-blue-600 dark:text-blue-400" />
        <p>
          <strong>Nota de referencia:</strong> Las distancias ida y vuelta y peajes desde{" "}
          <strong>Rancagua</strong> (Zonas 1–4) son valores aproximados para presupuestar ofertas rápidamente. Puedes editar todos los parámetros según la ubicación exacta del organismo y el precio vigente del combustible.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5 space-y-4 lg:col-span-2">
          <div>
            <h2 className="text-sm font-semibold text-ink mb-2">Zonas rápidas desde Rancagua</h2>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {TRAVEL_ZONES.map((z) => (
                <button
                  key={z.id}
                  type="button"
                  onClick={() => applyZone(z.id)}
                  className={cn(
                    "rounded-lg border p-3 text-left transition-colors",
                    selectedZone === z.id
                      ? "border-blue-600 bg-blue-50/50 dark:bg-blue-950/30"
                      : "border-border hover:bg-canvas/70"
                  )}
                >
                  <p className="text-xs font-semibold text-ink">{z.label}</p>
                  <p className="text-[11px] text-muted mt-0.5">{z.description}</p>
                  <p className="mt-1 text-[11px] font-mono text-muted tabular-nums">
                    ~{z.roundTripKm} km i/v · Peaje ref. {formatCLP(z.tollsClp)}
                  </p>
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 pt-2 border-t border-border">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Km ida y vuelta
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={roundTripKm}
                onChange={(e) => setRoundTripKm(Number(e.target.value) || 0)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Rendimiento (km/L)
              </label>
              <Input
                type="number"
                step="0.5"
                className="tabular-nums"
                value={kmPerLiter}
                onChange={(e) => setKmPerLiter(Number(e.target.value) || 1)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Precio combustible (CLP/L)
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={fuelPriceClp}
                onChange={(e) => setFuelPriceClp(Number(e.target.value) || 0)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Peajes por visita (CLP)
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={tollsPerVisit}
                onChange={(e) => setTollsPerVisit(Number(e.target.value) || 0)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Estacionamiento / visita (CLP)
              </label>
              <Input
                type="number"
                className="tabular-nums"
                value={parkingPerVisit}
                onChange={(e) => setParkingPerVisit(Number(e.target.value) || 0)}
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-muted">
                Cantidad de visitas
              </label>
              <Input
                type="number"
                min={1}
                className="tabular-nums"
                value={visitsCount}
                onChange={(e) => setVisitsCount(Number(e.target.value) || 1)}
              />
            </div>
          </div>
        </Card>

        <Card className="p-5 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Car className="h-4 w-4 text-blue-600" />
            Resumen de traslado
          </h2>
          <dl className="space-y-2.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Combustible por visita:</dt>
              <dd className="font-semibold text-ink tabular-nums">
                {formatCLP(calc.fuelPerVisit)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Peajes + estacionamiento:</dt>
              <dd className="font-semibold text-ink tabular-nums">
                {formatCLP(tollsPerVisit + parkingPerVisit)}
              </dd>
            </div>
            <div className="flex justify-between gap-2 border-t border-border pt-2">
              <dt className="text-muted">Costo total por visita:</dt>
              <dd className="font-bold text-ink tabular-nums">
                {formatCLP(calc.costPerVisit)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Distancia total ({visitsCount} visitas):</dt>
              <dd className="font-semibold text-ink tabular-nums">{calc.totalKm} km</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Costo por km:</dt>
              <dd className="font-semibold text-muted tabular-nums">{formatCLP(calc.costPerKm)}/km</dd>
            </div>
            <div className="flex justify-between gap-2 border-t border-border pt-2">
              <dt className="font-medium text-ink">Costo total traslados:</dt>
              <dd className="text-base font-bold text-blue-700 dark:text-blue-400 tabular-nums">
                {formatCLP(calc.totalCost)}
              </dd>
            </div>
          </dl>
        </Card>
      </div>
    </div>
  );
}

function ResaleCalculator() {
  const queryClient = useQueryClient();
  const [productName, setProductName] = useState("");
  const [brand, setBrand] = useState("");
  const [model, setModel] = useState("");
  const [sku, setSku] = useState("");
  const [quantity, setQuantity] = useState(1);
  const [distributor, setDistributor] = useState("");
  const [referenceUrl, setReferenceUrl] = useState("");
  const [unitCostClp, setUnitCostClp] = useState(450000);
  const [includesVat, setIncludesVat] = useState(true);
  const [hasStock, setHasStock] = useState(true);
  const [shippingCostClp, setShippingCostClp] = useState(15000);
  const [installationCostClp, setInstallationCostClp] = useState(0);
  const [warrantyCostClp, setWarrantyCostClp] = useState(0);
  const [targetMarginPct, setTargetMarginPct] = useState(20);
  const [supplierPaymentDays, setSupplierPaymentDays] = useState(0);
  const [buyerPaymentDays, setBuyerPaymentDays] = useState(30);
  const [confirmedCredit, setConfirmedCredit] = useState(false);
  const [notes, setNotes] = useState("");

  const quotesQuery = useQuery({
    queryKey: ["resale-quotes"],
    queryFn: api.listResaleQuotes,
  });

  const saveQuoteMutation = useMutation({
    mutationFn: api.createResaleQuote,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["resale-quotes"] });
    },
  });

  const deleteQuoteMutation = useMutation({
    mutationFn: api.deleteResaleQuote,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["resale-quotes"] });
    },
  });

  const calc = useMemo(() => {
    const qty = Math.max(1, quantity);
    const rawUnit = Math.max(0, unitCostClp);
    const unitGross = includesVat ? rawUnit : Math.round(rawUnit * 1.19);
    const equipmentCost = unitGross * qty;
    const extrasCost =
      Math.max(0, shippingCostClp) +
      Math.max(0, installationCostClp) +
      Math.max(0, warrantyCostClp);
    const totalCost = equipmentCost + extrasCost;

    const marginRate = Math.max(0, targetMarginPct) / 100;
    const minPrice = totalCost;
    const suggestedOffer = Math.round(totalCost * (1 + marginRate));
    const projectedMargin = suggestedOffer - totalCost;
    const financingDays = Math.max(0, buyerPaymentDays - supplierPaymentDays);
    const needsUpfrontCapital = financingDays > 0 || !confirmedCredit;
    const workingCapitalNeeded = needsUpfrontCapital ? totalCost : 0;

    let riskLevel: "Bajo" | "Medio" | "Alto" = "Bajo";
    if (!hasStock || (financingDays > 15 && !confirmedCredit) || targetMarginPct < 10) {
      riskLevel = "Alto";
    } else if (financingDays > 0 || !confirmedCredit || targetMarginPct < 15) {
      riskLevel = "Medio";
    }

    return {
      unitGross,
      equipmentCost,
      extrasCost,
      totalCost,
      minPrice,
      suggestedOffer,
      projectedMargin,
      financingDays,
      workingCapitalNeeded,
      riskLevel,
    };
  }, [
    quantity,
    unitCostClp,
    includesVat,
    hasStock,
    shippingCostClp,
    installationCostClp,
    warrantyCostClp,
    targetMarginPct,
    supplierPaymentDays,
    buyerPaymentDays,
    confirmedCredit,
  ]);

  const handleSave = (e: FormEvent) => {
    e.preventDefault();
    if (!productName.trim()) return;
    saveQuoteMutation.mutate({
      product_name: productName.trim(),
      brand: brand.trim() || null,
      model: model.trim() || null,
      sku: sku.trim() || null,
      quantity: Math.max(1, quantity),
      distributor: distributor.trim() || null,
      reference_url: referenceUrl.trim() || null,
      unit_cost_clp: Math.max(0, unitCostClp),
      includes_vat: includesVat,
      has_stock: hasStock,
      shipping_cost_clp: Math.max(0, shippingCostClp),
      installation_cost_clp: Math.max(0, installationCostClp),
      warranty_cost_clp: Math.max(0, warrantyCostClp),
      target_margin_pct: Math.max(0, targetMarginPct),
      supplier_payment_days: Math.max(0, supplierPaymentDays),
      buyer_payment_days: Math.max(0, buyerPaymentDays),
      confirmed_credit: confirmedCredit,
      notes: notes.trim() || null,
    });
  };

  const loadQuote = (q: ResaleQuote) => {
    setProductName(q.product_name);
    setBrand(q.brand || "");
    setModel(q.model || "");
    setSku(q.sku || "");
    setQuantity(q.quantity);
    setDistributor(q.distributor || "");
    setReferenceUrl(q.reference_url || "");
    setUnitCostClp(Number(q.unit_cost_clp));
    setIncludesVat(q.includes_vat);
    setHasStock(q.has_stock);
    setShippingCostClp(Number(q.shipping_cost_clp));
    setInstallationCostClp(Number(q.installation_cost_clp));
    setWarrantyCostClp(Number(q.warranty_cost_clp));
    setTargetMarginPct(Number(q.target_margin_pct));
    setSupplierPaymentDays(q.supplier_payment_days);
    setBuyerPaymentDays(q.buyer_payment_days);
    setConfirmedCredit(q.confirmed_credit);
    setNotes(q.notes || "");
  };

  const quotes = quotesQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <form onSubmit={handleSave} className="space-y-4">
            <h2 className="text-sm font-semibold text-ink">
              Evaluación de reventa tecnológica (Sección 21)
            </h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs text-muted">Producto / Equipamiento *</label>
                <Input
                  required
                  value={productName}
                  onChange={(e) => setProductName(e.target.value)}
                  placeholder="Ej: Notebook Lenovo ThinkPad E16"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Cantidad</label>
                <Input
                  type="number"
                  min={1}
                  className="tabular-nums"
                  value={quantity}
                  onChange={(e) => setQuantity(Number(e.target.value) || 1)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Marca</label>
                <Input value={brand} onChange={(e) => setBrand(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Modelo</label>
                <Input value={model} onChange={(e) => setModel(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">SKU / Parte</label>
                <Input value={sku} onChange={(e) => setSku(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Distribuidor / Mayorista</label>
                <Input
                  value={distributor}
                  onChange={(e) => setDistributor(e.target.value)}
                  placeholder="Ej: Ingram, Intcomex..."
                />
              </div>
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs text-muted">URL de referencia</label>
                <Input
                  value={referenceUrl}
                  onChange={(e) => setReferenceUrl(e.target.value)}
                  placeholder="https://..."
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Costo unitario (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={unitCostClp}
                  onChange={(e) => setUnitCostClp(Number(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Despacho total (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={shippingCostClp}
                  onChange={(e) => setShippingCostClp(Number(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Instalación / config. (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={installationCostClp}
                  onChange={(e) => setInstallationCostClp(Number(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Reserva garantía (CLP)</label>
                <Input
                  type="number"
                  className="tabular-nums"
                  value={warrantyCostClp}
                  onChange={(e) => setWarrantyCostClp(Number(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Margen objetivo (%)</label>
                <Input
                  type="number"
                  step="0.5"
                  className="tabular-nums"
                  value={targetMarginPct}
                  onChange={(e) => setTargetMarginPct(Number(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Plazo proveedor (días)</label>
                <Input
                  type="number"
                  min={0}
                  className="tabular-nums"
                  value={supplierPaymentDays}
                  onChange={(e) => setSupplierPaymentDays(Number(e.target.value) || 0)}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs text-muted">Plazo pago comprador (días)</label>
                <Input
                  type="number"
                  min={0}
                  className="tabular-nums"
                  value={buyerPaymentDays}
                  onChange={(e) => setBuyerPaymentDays(Number(e.target.value) || 0)}
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-4 pt-1 text-xs">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includesVat}
                  onChange={(e) => setIncludesVat(e.target.checked)}
                />
                Costo unitario incluye IVA
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={hasStock}
                  onChange={(e) => setHasStock(e.target.checked)}
                />
                Stock verificado en distribuidor
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={confirmedCredit}
                  onChange={(e) => setConfirmedCredit(e.target.checked)}
                />
                Crédito proveedor confirmado
              </label>
            </div>

            <div>
              <label className="mb-1 block text-xs text-muted">Notas / condiciones</label>
              <Input
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Garantía on-site, validez cotización mayorista..."
              />
            </div>

            {saveQuoteMutation.isError ? (
              <p className="text-xs text-red-600">{saveQuoteMutation.error.message}</p>
            ) : null}

            <div className="flex justify-end">
              <Button type="submit" size="sm" disabled={saveQuoteMutation.isPending}>
                <Save className="h-3.5 w-3.5" />
                {saveQuoteMutation.isPending ? "Guardando..." : "Guardar cotización"}
              </Button>
            </div>
          </form>
        </Card>

        <Card className="p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Evaluación de riesgo y margen</h2>
            <Badge
              variant={
                calc.riskLevel === "Bajo"
                  ? "green"
                  : calc.riskLevel === "Medio"
                    ? "amber"
                    : "red"
              }
            >
              Riesgo {calc.riskLevel}
            </Badge>
          </div>
          <dl className="space-y-2.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Costo unitario c/IVA:</dt>
              <dd className="font-semibold text-ink tabular-nums">{formatCLP(calc.unitGross)}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Mercadería ({quantity} u.):</dt>
              <dd className="font-semibold text-ink tabular-nums">
                {formatCLP(calc.equipmentCost)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Despacho + inst. + garantía:</dt>
              <dd className="font-semibold text-ink tabular-nums">{formatCLP(calc.extrasCost)}</dd>
            </div>
            <div className="flex justify-between gap-2 border-t border-border pt-2">
              <dt className="text-muted">Costo total / Precio mínimo:</dt>
              <dd className="font-bold text-ink tabular-nums">{formatCLP(calc.minPrice)}</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Oferta sugerida (+{targetMarginPct}%):</dt>
              <dd className="text-base font-bold text-blue-700 dark:text-blue-400 tabular-nums">
                {formatCLP(calc.suggestedOffer)}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Margen bruto proyectado:</dt>
              <dd className="font-bold text-emerald-700 dark:text-emerald-400 tabular-nums">
                {formatCLP(calc.projectedMargin)}
              </dd>
            </div>
            <div className="flex justify-between gap-2 border-t border-border pt-2">
              <dt className="text-muted">Días por financiar:</dt>
              <dd className="font-semibold text-ink tabular-nums">{calc.financingDays} días</dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Capital de trabajo necesario:</dt>
              <dd
                className={cn(
                  "font-bold tabular-nums",
                  calc.workingCapitalNeeded === 0
                    ? "text-emerald-700 dark:text-emerald-400"
                    : "text-red-600"
                )}
              >
                {formatCLP(calc.workingCapitalNeeded)}
              </dd>
            </div>
          </dl>
        </Card>
      </div>

      {/* Saved Resale Quotes */}
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 className="text-sm font-semibold text-ink">
            Cotizaciones de reventa guardadas ({quotes.length})
          </h2>
        </div>
        {quotes.length === 0 ? (
          <p className="p-5 text-xs text-muted">
            No hay cotizaciones guardadas aún. Completa el formulario superior y presiona «Guardar cotización».
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-canvas/70 text-[11px] font-semibold text-muted">
                <tr>
                  <th className="px-4 py-2.5">Producto</th>
                  <th className="px-4 py-2.5">Distribuidor</th>
                  <th className="px-4 py-2.5 text-right">Cant.</th>
                  <th className="px-4 py-2.5 text-right">Costo unit.</th>
                  <th className="px-4 py-2.5 text-right">Margen obj.</th>
                  <th className="px-4 py-2.5">Fecha</th>
                  <th className="px-4 py-2.5 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {quotes.map((q) => (
                  <tr key={q.id} className="hover:bg-canvas/40">
                    <td className="px-4 py-2.5">
                      <p className="font-medium text-ink">{q.product_name}</p>
                      <p className="text-[11px] text-muted">
                        {[q.brand, q.model, q.sku].filter(Boolean).join(" · ") || "Sin detalle"}
                      </p>
                    </td>
                    <td className="px-4 py-2.5 text-muted">{q.distributor || "—"}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{q.quantity}</td>
                    <td className="px-4 py-2.5 text-right font-semibold text-ink tabular-nums">
                      {formatCLP(q.unit_cost_clp)}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{q.target_margin_pct}%</td>
                    <td className="px-4 py-2.5 text-muted tabular-nums">
                      {formatDateCL(q.created_at, false)}
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <Button size="sm" variant="outline" onClick={() => loadQuote(q)}>
                          Cargar
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => deleteQuoteMutation.mutate(q.id)}
                          aria-label="Eliminar cotización"
                        >
                          <Trash2 className="h-3.5 w-3.5 text-red-600" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

import { Link } from "react-router-dom";
import { ArrowRight, Layers } from "lucide-react";

import { Badge, Card } from "@/components/ui/primitives";

export function MilestonePlaceholderPage({
  title,
  milestone,
  description,
}: {
  title: string;
  milestone: string;
  description: string;
}) {
  return (
    <Card className="p-8 max-w-2xl space-y-4">
      <div className="flex items-center gap-2">
        <Layers className="h-5 w-5 text-blue-600" />
        <Badge variant="blue">{milestone}</Badge>
      </div>
      <h1 className="text-xl font-bold text-ink">{title}</h1>
      <p className="text-sm text-muted leading-relaxed">{description}</p>
      <div className="pt-2">
        <Link
          to="/radar"
          className="inline-flex h-9 items-center gap-2 rounded-lg bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700"
        >
          Ir al Radar de oportunidades
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </Card>
  );
}

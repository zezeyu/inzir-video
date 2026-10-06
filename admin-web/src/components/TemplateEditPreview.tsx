// 编辑页预览所需的同源渲染：封面叠加层复用样式卡片实现，
// 图例行用完整（非 compact）版。保证「画布 = 卡片」同一套渲染（T-07）。

export { CoverOverlay } from "./TemplateStyleCard";

import type { EnumsPayload, Template } from "../api/types";
import { ElementLegend } from "./renderers";

export function ElementLegendRow({
  template,
  enums,
}: {
  template: Template;
  enums: EnumsPayload;
}) {
  const voice = enums.voice_templates.find((t) => t.id === template.voice_template);
  const transition = enums.transitions.find((t) => t.id === template.transition_id);
  const bgm = enums.bgm_types.find((t) => t.id === template.bgm_type);
  const rhythmName = enums.rhythms.find((r) => r.id === template.rhythm)?.name ?? "";
  return (
    <ElementLegend
      rhythm={template.rhythm}
      rhythmName={rhythmName}
      transition={transition ?? null}
      voice={voice ?? null}
      bgmName={bgm?.name ?? ""}
      bgmVolume={template.bgm_volume}
    />
  );
}

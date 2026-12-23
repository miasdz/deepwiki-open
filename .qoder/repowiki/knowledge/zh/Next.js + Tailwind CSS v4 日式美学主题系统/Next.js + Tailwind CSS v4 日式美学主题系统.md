---
kind: frontend_style
name: Next.js + Tailwind CSS v4 日式美学主题系统
category: frontend_style
scope:
    - '**'
source_files:
    - tailwind.config.js
    - src/app/globals.css
    - postcss.config.mjs
    - src/app/layout.tsx
    - src/components/theme-toggle.tsx
    - package.json
---

## 1. 使用的系统与工具

前端基于 **Next.js App Router**（`next@^15.5.28`，React 19），样式体系以 **Tailwind CSS v4** 为核心，通过 `@tailwindcss/postcss` 插件接入 PostCSS。项目未使用任何 UI 组件库（如 shadcn、AntD 等），所有视觉样式均手写于 CSS 与 Tailwind 类名中。

关键依赖：
- `tailwindcss@^4`、`@tailwindcss/postcss@^4`（PostCSS 插件）
- `next-themes@^0.4.6`（主题切换）
- `react-icons@^5.5.0`（图标）
- `mermaid`、`react-markdown`、`rehype-katex`、`remark-gfm`、`remark-math`、`react-syntax-highlighter`（内容渲染相关，非样式框架）

构建脚本在 `package.json` 中定义：`dev` 使用 `next dev --turbopack`，`build`/`start` 为常规 Next 命令，`lint` 走 `next lint`。

## 2. 核心文件

- `tailwind.config.js`：Tailwind 配置入口，仅声明 `darkMode: 'selector'` 与 `content` glob。
- `src/app/globals.css`：全局样式与主题变量集中地，导入 Tailwind 并定义 CSS 自定义属性。
- `postcss.config.mjs`：启用 `@tailwindcss/postcss`。
- `src/app/layout.tsx`：根布局，引入 `globals.css` 并通过 `next-themes` 的 `ThemeProvider` 包裹应用。
- `src/components/theme-toggle.tsx`：明暗主题切换按钮组件。

## 3. 架构与设计约定

### 3.1 主题机制（data-theme 选择器）

主题通过 HTML 元素的 `data-theme` 属性驱动，而非 class 或媒体查询：

- `src/app/layout.tsx` 中 `<html>` 标签由 `ThemeProvider attribute="data-theme" defaultTheme="system" enableSystem` 管理，即主题状态写入 `document.documentElement` 的 `data-theme` 属性。
- `src/app/globals.css` 中通过 `@custom-variant dark (&:where([data-theme="dark"], [data-theme="dark"] *))` 注册 Tailwind 的 `dark:` 变体，使其匹配 `[data-theme="dark"]`。
- 同时用 `:root` 与 `html[data-theme='dark']` 两套 CSS 自定义属性（`--background`、`--foreground`、`--accent-primary`、`--accent-secondary`、`--border-color`、`--card-bg`、`--highlight`、`--muted`、`--link-color`、`--shadow-color`）分别定义浅色与深色配色。

### 3.2 设计令牌（Design Tokens）

所有颜色、字体、阴影均以 CSS 自定义属性形式集中在 `globals.css` 的 `:root` / `html[data-theme='dark']` 块中，并在 `@theme inline { ... }` 块中映射到 Tailwind 内置 token：

- `--color-background` → `var(--background)`
- `--color-foreground` → `var(--foreground)`
- `--font-sans` → `'Noto Sans JP', sans-serif`
- `--font-mono` → `'Geist Mono', monospace`
- `--font-geist-sans` / `--font-geist-mono` / `--font-serif-jp` 也一并映射

字体通过 Google Fonts 在 `layout.tsx` 的 `<head>` 中以 `<link>` 预加载注入（`Geist Mono`、`Noto Sans JP`、`Noto Serif JP`）。

### 3.3 日式美学风格

`globals.css` 注释明确说明采用「Japanese aesthetic color palette」：

- 浅色模式背景 `#f8f4e6`（和纸色）、强调色 `#9b7cb9`（富士紫）、辅助色 `#d7c4bb`（木染米）、高亮 `#e8927c`（茜红）、中性色 `#a59e8c`（鼠灰）。
- 深色模式对应调整为深炭底、薰衣草紫、暖棕、柔红等。

此外定义了若干复用类名作为“日式组件”：
- `.paper-texture`：带 SVG 噪点纹理的背景（深浅模式各一套）。
- `.btn-japanese`：强调色按钮，hover 时变为高亮色并叠加白色遮罩动画。
- `.input-japanese`：透明背景 + 边框输入框，focus 时边框变为强调色并带发光阴影。
- `.card-japanese`：卡片容器，hover 时增加阴影。
- `.line-clamp-1/2/3`：手动实现的文本截断 utility。
- `.shadow-custom`：统一的柔和阴影。

### 3.4 响应式策略

项目未引入额外的响应式框架，完全依赖 Tailwind 的响应式前缀（`sm:`、`md:`、`lg:` 等）与 Flex/Grid 布局。`tailwind.config.js` 未自定义 `screens`，使用 Tailwind v4 默认断点。

### 3.5 组件级样式组织

- 无 SCSS/Less，纯 CSS + Tailwind 原子类混用。
- 组件内样式以 JSX `className` 字符串为主（如 `theme-toggle.tsx` 直接写 Tailwind 类），少量全局样式放在 `globals.css`。
- 未使用 CSS Modules 或 styled-components 等方案。

## 4. 约定与约束

- **主题开关必须通过 `data-theme` 属性**：`ThemeProvider` 配置 `attribute="data-theme"`，且 `dark:` 变体通过 `@custom-variant dark` 绑定到 `[data-theme="dark"]`，因此新增样式若需支持暗色应遵循此选择器约定。
- **颜色必须使用 CSS 自定义属性**：组件中引用颜色一律使用 `var(--xxx)`（如 `bg-[var(--background)]`、`text-[var(--foreground)]`），避免硬编码十六进制值。
- **Tailwind content 扫描范围固定**：`tailwind.config.js` 的 `content` 数组限定为 `./src/pages/**/*.{js,ts,jsx,tsx,mdx}`、`./src/components/**/*.{...}`、`./src/app/**/*.{...}`，新增目录需同步更新否则样式不会被生成。
- **字体统一通过 Google Fonts 注入**：`layout.tsx` 中集中引入 `Geist Mono`、`Noto Sans JP`、`Noto Serif JP`，新字体应在此处添加而非分散在各组件。
- **无第三方 UI 组件库**：项目中不存在 `@shadcn/ui`、`@mui`、`antd` 等依赖，所有交互控件（按钮、输入、卡片）均为自实现。
- **PostCSS 仅挂载 `@tailwindcss/postcss`**：`postcss.config.mjs` 未引入其他插件，样式处理链保持极简。

## 5. 总结

该仓库的前端样式体系是：**Next.js App Router + Tailwind CSS v4 + next-themes** 的组合，通过 `data-theme` 属性驱动明暗主题，所有设计令牌以 CSS 自定义属性集中管理，配合少量手工定义的“日式”复用类名（`.btn-japanese`、`.card-japanese`、`.paper-texture` 等）形成一致的视觉语言。没有引入 UI 组件库，样式以原子类 + 全局 CSS 混合的方式组织。
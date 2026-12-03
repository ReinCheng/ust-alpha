# Bilingual MkDocs Material for UST Alpha Lab

Use `mkdocs-static-i18n` with the suffix layout. One source tree, navigation and Pages deployment support both languages and preserve existing English URLs. English stays at `/ust-alpha/` and Simplified Chinese uses `/ust-alpha/zh/`. [Suffix layout and URL rules](https://ultrabug.github.io/mkdocs-static-i18n/setup/choosing-the-structure/)

## Configuration for the existing site

Add the site dependencies with `uv add --group site mkdocs-static-i18n jieba` and lock the tested versions. Keep the current `site_url`, `docs_dir: website`, Material theme, navigation targets and Markdown extensions. Replace the current `plugins` block with the following. [Material integration](https://ultrabug.github.io/mkdocs-static-i18n/setup/setting-up-material/) · [Language options](https://ultrabug.github.io/mkdocs-static-i18n/setup/setting-up-languages/)

```yaml
plugins:
  - search:
      lang: [en, zh]
      separator: '[\s\u200b\u3000\-、。，．？！；：]+'
  - mkdocs-jupyter:
      execute: false
      include_source: true
      ignore_h1_titles: true
      include: ["notebooks/*.ipynb"]
  - i18n:
      docs_structure: suffix
      fallback_to_default: true
      reconfigure_material: true
      reconfigure_search: true
      languages:
        - {locale: en, name: English, default: true, build: true}
        - locale: zh
          name: 简体中文
          build: true
          site_description: 关于美国国债、SOFR 和联邦基金期货日内及短周期阿尔法的工作论文。
          copyright: 仅供研究，不构成投资建议。本站不发布数据供应商的市场数据。
          theme:
            palette:
              - {media: "(prefers-color-scheme: light)", scheme: default, primary: custom, accent: custom, toggle: {icon: material/weather-night, name: 深色模式}}
              - {media: "(prefers-color-scheme: dark)", scheme: slate, primary: custom, accent: custom, toggle: {icon: material/weather-sunny, name: 浅色模式}}
          nav_translations: {
            Home: 首页, Findings: 研究发现, Papers: 论文, Research order: 研究顺序, Macro events: 宏观事件, "Economic data releases (08:30)": "经济数据发布（08:30）",
            "First-minute reversal (GK-112)": "首分钟反转（GK-112）", Notebook: 研究笔记本, "Central bank (FOMC)": "央行（FOMC）", "Drift around FOMC meetings (FOMC-1)": "FOMC 会议前后的价格漂移（FOMC-1）",
            "Treasury supply (auctions)": "国债供给（招标）", "Auction price pressure (AUC-1)": "国债招标价格压力（AUC-1）", "Pre-refunding gain (REF-1)": "再融资公告前收益（REF-1）",
            Calendar and flows: 日历与资金流, Month end: 月末, "Month-end duration bid (EOM-1)": "月末久期买盘（EOM-1）", Intraday seasonality: 日内季节性,
            "Momentum into the 15:00 settlement (SEAS-1)": "15:00 结算前的动量（SEAS-1）", "Time-of-day drift across the session (SEAS-2)": "全交易时段的日内时段漂移（SEAS-2）",
            Order flow and microstructure: 订单流与市场微观结构, Trade flow: 成交流, "Order flow, continuation and the strip-wide fade (OFI-1)": "订单流、趋势延续与跨期限反向交易（OFI-1）",
            Curve and relative value: 曲线与相对价值, Curve and butterfly: 曲线与蝶式价差, "Curve and butterfly reversion (CRV-1)": "曲线与蝶式价差的均值回归（CRV-1）",
            Cross-asset: 跨资产, Lead-lag: 领先滞后关系, "Equity and macro futures leading Treasuries (XA-1)": "股指及宏观资产期货领先于国债期货（XA-1）",
            Rate risk premia: 利率风险溢价, Fed funds and SOFR futures: 联邦基金期货与 SOFR 期货, "Fed funds futures premium (ZQ-1)": "联邦基金期货风险溢价（ZQ-1）",
            Portfolio: 投资组合, Data: 数据, Free data plan: 免费数据获取计划, Layout contract: 数据布局规范, Audit notebook: 审计笔记本, Earlier 1-second archive audit: 早期 1 秒数据存档审计,
            Research: 研究, Trials log: 试验日志, Idea library: 研究构想库, Idea list notebook: 构想清单笔记本, "Round-3 quick tests": 第三轮快速测试, Hedge-fund pod strategies: 对冲基金独立交易小组策略,
            Pod strategies notebook: 交易小组策略笔记本, Roadmap: 研究路线图, Team: 团队, Updates: 更新记录}
```

Put the samples at `website/findings.zh.md` and `website/signals/eom-1.zh.md`. Keep page and asset references unsuffixed. The switcher uses the corresponding page route and the plugin sets Material’s UI language per locale. A missing translation renders the English body under `/zh/` with Chinese navigation. In a Material template override, when `i18n_page_locale == "zh" and i18n_file_locale == "en"`, show “本页暂为英文” and mark the article `lang="en"`. [Content and assets](https://ultrabug.github.io/mkdocs-static-i18n/setup/translating-content/) · [Fallback](https://ultrabug.github.io/mkdocs-static-i18n/setup/controlling-your-builds/) · [Template context](https://github.com/ultrabug/mkdocs-static-i18n/blob/main/mkdocs_static_i18n/plugin.py)

Localize strings from `scripts/build_site.py` in paired `_gen/*.zh.md` snippets and include those paths explicitly from Chinese pages. Localize text inside figures, PDFs and rendered notebooks during rollout. Use `name.zh.png` and `name.zh.pdf` alongside shared assets, with unsuffixed links. Keep explicit heading IDs and mirror any already-linked English heading IDs when translating their headings. Use a Unicode-aware slugger for new Chinese anchors. [Localized assets](https://ultrabug.github.io/mkdocs-static-i18n/setup/translating-content/) · [Material heading guidance](https://squidfunk.github.io/mkdocs-material/setup/changing-the-language/#site-language)

Use Material’s search plugin with both languages and Jieba segmentation at build time. The separator recognizes the zero-width spaces that mark Chinese word boundaries in the merged index. The i18n plugin deduplicates identical English fallback entries. If specialist compounds split poorly, add them to a Jieba user dictionary and set `search.jieba_dict_user`. Test `月末`, `留出期`, `久期` and `EOM-1` in the built site. [Material search](https://squidfunk.github.io/mkdocs-material/plugins/search/#segmentation) · [Chinese locale separator](https://github.com/squidfunk/mkdocs-material/blob/master/material/templates/partials/languages/zh.html) · [i18n search](https://ultrabug.github.io/mkdocs-static-i18n/setup/setting-up-search/)

Keep `pymdownx.arithmatex: {generic: true}`, `assets/mathjax.js` and MathJax 3 in their current order. The existing `document$.subscribe(...)` callback retypesets after instant navigation. TeX stays byte-identical for either language. Run `uv sync --locked --group site` and `make site`, then smoke-test the toggle, fallback, anchors, notebook/PDF links and math after navigation under the Pages prefix. [Material MathJax setup](https://squidfunk.github.io/mkdocs-material/reference/math/#mathjax)

**Two builds with Material’s alternate links.** Use two configs inheriting a shared base. The English build uses `website/`, `theme.language: en` and the existing `site_url`. Stage the same relative tree for Chinese, use `theme.language: zh`, append `zh/` to `site_url`, and assemble the Chinese output inside `site/zh/` after building English. Put `extra: {alternate: [{name: English, link: /ust-alpha/, lang: en}, {name: 简体中文, link: /ust-alpha/zh/, lang: zh}]}` in both. Material 9.7+ can switch in place for matching paths. Each build has its own search index and language settings. Missing translations require a staging rule to copy English or a route to the English page. This adds a second build and a route/asset assembly step. [Material alternate selector](https://squidfunk.github.io/mkdocs-material/setup/changing-the-language/#site-language-selector) · [MkDocs config inheritance](https://www.mkdocs.org/user-guide/configuration/#configuration-inheritance)

**Translation freshness.** In a versioned manifest keyed by unsuffixed path, record SHA-256 digests of LF-normalized English Markdown and the English inputs of translated snippets or figures. Hash stable generator inputs and exclude build timestamps. CI walks the public page inventory, lists missing translations, and fails on orphan translations or a missing or mismatched digest for any existing pair. Update digests after reviewing the English diff and corresponding Chinese text. Allow visibly labeled English fallbacks during rollout, then require coverage for every public page.

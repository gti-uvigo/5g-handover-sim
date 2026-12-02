// The pages are the Markdown files of ../docs, so the repository and the website share one source.
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';

// GitHub Pages of the upstream repository by default; the deploy workflow sets both for the repository it runs in.
const url = process.env.SITE_URL || 'https://gti-uvigo.github.io';
const baseUrl = process.env.BASE_URL || '/5g-handover-sim/';
const repo = 'https://github.com/gti-uvigo/5g-handover-sim';

export default {
  title: '5G Handover Simulator',
  tagline: 'End-to-end handover simulator for 5G heterogeneous networks (ns-3 + 5G-LENA traces, Python algorithms)',
  url,
  baseUrl,
  onBrokenLinks: 'throw',
  // docs/*.md are plain Markdown (paths like <ue>/<gnb> are not JSX)
  markdown: {format: 'detect', hooks: {onBrokenMarkdownLinks: 'throw'}},
  i18n: {defaultLocale: 'en', locales: ['en']},
  presets: [
    [
      'classic',
      {
        docs: {
          path: '../docs',
          routeBasePath: 'docs',
          sidebarPath: './sidebars.js',
          remarkPlugins: [remarkMath],
          rehypePlugins: [rehypeKatex],
        },
        blog: false,
        theme: {customCss: './src/css/custom.css'},
      },
    ],
  ],
  themeConfig: {
    navbar: {
      title: '5G Handover Simulator',
      items: [
        {type: 'docSidebar', sidebarId: 'docs', position: 'left', label: 'Documentation'},
        {href: repo, label: 'GitHub', position: 'right'},
      ],
    },
    footer: {
      style: 'dark',
      links: [
        {
          title: 'Project',
          items: [
            {label: 'Source code', href: repo},
            {label: 'Code DOI (Zenodo)', href: 'https://doi.org/10.5281/zenodo.15772613'},
            {label: 'Paper (IEEE OJCOMS)', href: 'https://doi.org/10.1109/OJCOMS.2025.3649168'},
          ],
        },
      ],
      copyright: 'Handover simulator under the MIT License, network simulator under GPL-2.0.',
    },
    prism: {additionalLanguages: ['bash', 'json', 'yaml']},
  },
};

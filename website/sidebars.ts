import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

// This runs in Node.js - Don't use client-side code here (browser APIs, JSX...)

/**
 * Creating a sidebar enables you to:
 - create an ordered group of docs
 - render a sidebar for each doc of that group
 - provide next/previous navigation

 The sidebars can be generated from the filesystem, or explicitly defined here.

 Create as many sidebars as you want.
 */
const sidebars: SidebarsConfig = {
  hardwareSidebar: [
    {
      type: 'category',
      label: 'Build your own',
      collapsed: false,
      items: [
        'getting-started',
        'fabrication/ordering-jlcpcb',
        'outdoor-assembly',
      ],
    },
    {
      type: 'category',
      label: 'SunSprout Hub',
      collapsed: false,
      items: [
        'overview',
        'dimensions',
        'pinout',
        'connectors',
        'firmware',
        'notes',
        'testing-status',
        'current-measurements',
        'firmware-status',
        'use-cases',
        'design-files',
        'attribution',
      ],
    },
    {
      type: 'category',
      label: 'SunSprout Satellite',
      collapsed: false,
      items: [
        'satellite-overview',
        'satellite-pinout',
        'satellite-dimensions',
        'satellite-testing-status',
      ],
    },
  ],
};

export default sidebars;

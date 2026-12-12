/**
 * CE.SDK Video Editor Starterkit - Main Entry Point
 *
 * A complete video editor for editing clips, adding effects, and exporting to MP4.
 *
 * @see https://img.ly/docs/cesdk/js/get-started/overview-e18f40/
 */

import CreativeEditorSDK from '@cesdk/cesdk-js';

import { initVideoEditor } from './imgly';
import { DEMO_ASSETS_BASE_URL } from './imgly/demo-assets';


// ============================================================================
// Configuration
// ============================================================================

const config = {
  userId: 'starterkit-video-editor-user',
  // Without a license the editor runs and exports carry a watermark.
  license: import.meta.env.VITE_CESDK_LICENSE,

  // IMG.LY CDN (for quick testing only, NOT recommended for production)

  // Local assets for development

};

// ============================================================================
// Brand look: dark UI with the mint accent of the food-tech promo videos
// ============================================================================

function applyBrandLook(cesdk: CreativeEditorSDK) {
  cesdk.ui.setTheme('dark');
  const brandTheme = document.createElement('style');
  brandTheme.textContent = `
    .ubq-public {
      --ubq-interactive-accent-default: #3ee0a1;
      --ubq-interactive-accent-hover: #2fc78c;
      --ubq-interactive-accent-pressed: #24ad78;
      --ubq-foreground-accent: #04170f;
    }
  `;
  document.head.appendChild(brandTheme);

  // Brand colors as swatches in the color picker, ahead of the defaults.
  const brandColors = {
    'Deep green': '#0b2a20',
    'Forest green': '#138a5e',
    Mint: '#6dffc2',
    Lime: '#c4ff86',
    Gold: '#ffc94d',
  };
  const c = (hex: string, at: number) =>
    parseInt(hex.slice(at, at + 2), 16) / 255;
  cesdk.engine.asset.addLocalSource('brand-colors');
  for (const [label, hex] of Object.entries(brandColors)) {
    cesdk.engine.asset.addAssetToSource('brand-colors', {
      id: hex,
      label: { en: label },
      payload: {
        color: { colorSpace: 'sRGB', r: c(hex, 1), g: c(hex, 3), b: c(hex, 5) },
      },
    });
  }
  cesdk.ui.updateAssetLibraryEntry('ly.img.colors', {
    sourceIds: ({ currentIds }) => ['brand-colors', ...currentIds],
  });
  cesdk.i18n.setTranslations({
    en: { 'libraries.brand-colors.label': 'Brand colors' },
  });
}

// ============================================================================
// Initialize Video Editor
// ============================================================================

CreativeEditorSDK.create('#cesdk_container', config)
  .then(async (cesdk) => {

    await initVideoEditor(cesdk);
    applyBrandLook(cesdk);
    // ============================================================================
    // Scene Loading
    // ============================================================================

    await cesdk.load(
      `${DEMO_ASSETS_BASE_URL}/assets/templates/lunar-video-default/scene.scene`
    );
  })
  .catch((error) => {
    // eslint-disable-next-line no-console
    console.error('Failed to initialize CE.SDK:', error);
  });

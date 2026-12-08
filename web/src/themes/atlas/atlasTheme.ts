// Тема «Атлас»: цвета топографической карты. Палитра и шрифты согласованы в макетах этапа 2.
import {defineTheme, type TokenValue} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral';

/** Цвета карты: [день, ночь]. */
const map = {
  paper: ['#ffffff', '#0f1a23'],
  sheet: ['#ffffff', '#132230'],
  muted: ['#f4f6f7', '#172836'],
  ink: ['#1c1c1a', '#e4ebee'],
  caption: ['#596068', '#9aa8b2'],
  faint: ['#b6bfc6', '#4a5a66'],
  grid: ['#eef1f3', '#16252f'],
  rule: ['#d5dade', '#253747'],
  ruleStrong: ['#b6bfc6', '#3a5060'],
  control: ['#7f8992', '#62788a'],
  water: ['#1d6aab', '#6cb2e6'],
  waterTint: ['#e3eff8', '#173a55'],
  forest: ['#d6eac4', '#1d3826'],
  forestInk: ['#36652b', '#9ccb8a'],
  relief: ['#9b5429', '#d08b5c'],
  reliefTint: ['#f3dfcc', '#3a2618'],
  road: ['#cf3f1c', '#ff7a52'],
  roadTint: ['#f8dcd3', '#3d1c14'],
} satisfies Record<string, [string, string]>;

const onFill: TokenValue = ['#ffffff', '#0f1a23'];
const sans = '"PT Sans", -apple-system, "Segoe UI", Roboto, Arial, sans-serif';

/** Цвета, которые читают варианты темы: сетка листа и выделение в поиске. */
const atlasLocalTokens: Record<string, TokenValue> = {
  '--atlas-grid': map.grid,
  '--atlas-mark': map.reliefTint,
};

/** Тема рисует оба режима: день и ночь. */
export const colorModes = ['light', 'dark'] as const;

export const atlasTheme = defineTheme({
  name: 'atlas',
  extends: neutralTheme,
  localTokens: atlasLocalTokens,

  // Заголовки, номера и подписи — PT Sans Narrow 700, текст — PT Sans, ключи и коммиты — PT Mono.
  typography: {
    scale: {base: 16, ratio: 1.2},
    body: {family: 'PT Sans', fallbacks: '-apple-system, "Segoe UI", Roboto, Arial, sans-serif'},
    heading: {
      family: 'PT Sans Narrow',
      fallbacks: sans,
      weights: {1: 'bold', 2: 'bold', 3: 'bold', 4: 'bold', 5: 'bold', 6: 'bold'},
    },
    code: {family: 'PT Mono', fallbacks: 'ui-monospace, "SF Mono", Menlo, Consolas, monospace'},
  },
  radius: {base: 2, multiplier: 1},

  // На узком экране крупные заголовки лендинга и страниц уменьшаются.
  adaptations: {
    rules: [
      {
        when: {width: {below: 'md'}},
        value: {
          tokens: {
            '--text-display-1-size': '2.75rem',
            '--text-display-2-size': '2.125rem',
            '--text-heading-1-size': '2rem',
          },
        },
      },
    ],
  },

  tokens: {
    // Шкала заголовков по макетам: первый экран лендинга, разделы лендинга, страницы приложения.
    '--text-display-1-size': '4.75rem',
    '--text-display-1-leading': '1',
    '--text-display-1-weight': 'var(--font-weight-bold)',
    '--text-display-2-size': '3rem',
    '--text-display-2-leading': '1.05',
    '--text-display-2-weight': 'var(--font-weight-bold)',
    '--text-heading-1-size': '2.5rem',
    '--text-heading-1-leading': '1.1',
    '--text-heading-2-size': '1.5rem',
    '--text-heading-2-leading': '1.2',
    '--text-heading-3-size': '1.25rem',

    '--color-background-body': map.paper,
    '--color-background-surface': map.sheet,
    '--color-background-card': map.sheet,
    '--color-background-popover': map.sheet,
    '--color-background-muted': map.muted,

    '--color-text-primary': map.ink,
    '--color-text-secondary': map.caption,
    '--color-text-disabled': map.faint,
    '--color-text-accent': map.water,
    '--color-icon-primary': map.ink,
    '--color-icon-secondary': map.caption,
    '--color-icon-disabled': map.faint,
    '--color-icon-accent': map.water,

    '--color-accent': map.water,
    '--color-accent-muted': map.waterTint,
    '--color-on-accent': onFill,

    '--color-border': map.rule,
    '--color-border-emphasized': map.ruleStrong,
    '--color-border-control': map.control,

    '--color-info': map.water,
    '--color-info-muted': map.waterTint,
    '--color-text-info': map.water,
    '--color-icon-info': map.water,
    '--color-on-info': onFill,
    '--color-on-info-muted': map.water,
    '--color-border-info': map.water,

    '--color-success': map.forestInk,
    '--color-success-muted': map.forest,
    '--color-text-success': map.forestInk,
    '--color-icon-success': map.forestInk,
    '--color-on-success': onFill,
    '--color-on-success-muted': map.forestInk,
    '--color-border-success': map.forestInk,

    '--color-warning': map.relief,
    '--color-warning-muted': map.reliefTint,
    '--color-text-warning': map.relief,
    '--color-icon-warning': map.relief,
    '--color-on-warning': onFill,
    '--color-on-warning-muted': map.relief,
    '--color-border-warning': map.relief,

    '--color-error': map.road,
    '--color-error-muted': map.roadTint,
    '--color-text-error': map.road,
    '--color-icon-error': map.road,
    '--color-on-error': onFill,
    '--color-on-error-muted': map.road,
    '--color-border-error': map.road,

    // Цветные семейства компонентов идут от тех же цветов карты.
    '--color-background-green': map.forest,
    '--color-border-green': map.forestInk,
    '--color-text-green': map.forestInk,
    '--color-icon-green': map.forestInk,
    '--color-background-blue': map.waterTint,
    '--color-border-blue': map.water,
    '--color-text-blue': map.water,
    '--color-icon-blue': map.water,
    '--color-background-orange': map.reliefTint,
    '--color-border-orange': map.relief,
    '--color-text-orange': map.relief,
    '--color-icon-orange': map.relief,
    '--color-background-red': map.roadTint,
    '--color-border-red': map.road,
    '--color-text-red': map.road,
    '--color-icon-red': map.road,
    '--color-background-gray': map.muted,
    '--color-border-gray': map.rule,
    '--color-text-gray': map.caption,
    '--color-icon-gray': map.caption,
  },

  components: {
    // Номера задач, решений и находок: узкий полужирный, как подписи на карте.
    text: {
      'type:ref': {fontFamily: 'var(--font-family-heading)', fontWeight: 'bold'},
      // Курсив — только цитаты владельца, как названия рек на карте.
      'type:quote': {fontStyle: 'italic'},
      'type:mark': {backgroundColor: 'var(--atlas-mark)', color: 'var(--color-text-primary)'},
      'color:success': {color: 'var(--color-text-success)'},
      'color:warning': {color: 'var(--color-text-warning)'},
      'color:error': {color: 'var(--color-text-error)'},
    },
    // Карточка задачи на доске: обычная — штрих, заблокированная — пунктир дороги, черновик — пунктир сетки.
    card: {
      'variant:task': {borderColor: 'var(--color-text-primary)', borderStyle: 'solid', borderWidth: '1px'},
      'variant:blocked': {borderColor: 'var(--color-border-error)', borderStyle: 'dashed', borderWidth: '1.5px'},
      'variant:draft': {borderColor: 'var(--color-border-emphasized)', borderStyle: 'dashed', borderWidth: '1.5px'},
      // Рамка штрихом: блок кода коммита, шаги подключения.
      'variant:ink': {borderColor: 'var(--color-text-primary)', borderStyle: 'solid', borderWidth: '1.5px'},
      // Рамка водой: предложенное решение.
      'variant:water': {borderColor: 'var(--color-accent)', borderStyle: 'solid', borderWidth: '1.5px'},
    },
    section: {
      // Колонка «Принята»: заливка леса.
      'variant:forest': {backgroundColor: 'var(--color-background-green)'},
      // Лист карты: километровая сетка под доской и блоком подключения.
      'variant:map': {
        backgroundColor: 'var(--color-background-body)',
        backgroundImage:
          'linear-gradient(var(--atlas-grid) 1px, transparent 1px), linear-gradient(90deg, var(--atlas-grid) 1px, transparent 1px)',
        backgroundSize: '44px 44px',
      },
    },
  },
});

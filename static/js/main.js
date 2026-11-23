const menu = document.querySelector('.menu-toggle');
const siteNav = document.querySelector('#site-nav');
const narrowScreen = matchMedia('(max-width: 660px)');

function syncMenu() {
  menu.hidden = !narrowScreen.matches;
  siteNav.hidden = narrowScreen.matches;
  menu.setAttribute('aria-expanded', 'false');
}

syncMenu();
narrowScreen.addEventListener('change', syncMenu);
menu.addEventListener('click', () => {
  siteNav.hidden = !siteNav.hidden;
  menu.setAttribute('aria-expanded', String(!siteNav.hidden));
});

document.querySelectorAll('.message-dismiss').forEach(button => {
  button.hidden = false;
  button.addEventListener('click', () => button.closest('.site-message').remove());
});

const guideSwitch = document.querySelector('[data-guide-switch]');
if (guideSwitch) {
  const tabs = [...guideSwitch.querySelectorAll('a')];
  const panels = tabs.map(tab => document.querySelector(tab.hash));

  function showGuide(activeIndex) {
    tabs.forEach((tab, index) => {
      const selected = index === activeIndex;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
      panels[index].hidden = !selected;
    });
  }

  guideSwitch.setAttribute('role', 'tablist');
  guideSwitch.setAttribute('aria-label', 'Choose a guide');
  tabs.forEach((tab, index) => {
    const panel = panels[index];
    tab.setAttribute('role', 'tab');
    tab.setAttribute('aria-controls', panel.id);
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', tab.id);
    panel.tabIndex = 0;

    tab.addEventListener('click', event => {
      event.preventDefault();
      showGuide(index);
    });
    tab.addEventListener('keydown', event => {
      const navigation = {
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
        ' ': index,
      };
      if (!(event.key in navigation)) return;
      event.preventDefault();
      const next = navigation[event.key];
      showGuide(next);
      tabs[next].focus();
    });
  });
  showGuide(Math.max(0, tabs.findIndex(tab => tab.hash === location.hash)));
}

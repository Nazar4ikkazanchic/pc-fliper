"""Run against a running server. Uses a separate demo DB when launched by yourself."""
import os
from playwright.sync_api import sync_playwright, expect

BASE=os.environ.get('BASE_URL','http://127.0.0.1:8000')
TOKEN=os.environ.get('FLIPPER_ACCESS_TOKEN','')
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE)
    page.get_by_label('Код доступу',exact=True).fill(TOKEN)
    page.get_by_role('button',name='Увійти в CRM').click()
    expect(page.get_by_role('heading',name='Дашборд',exact=True)).to_be_visible(timeout=15000)
    for label,heading in [('Снайпер','Парсер комплектуючих'),('Ринок','Парсер продажів ПК'),('Збірка','Конструктор ПК'),('Фінанси','Мої збірки та фінанси'),('Опції','Налаштування')]:
        page.locator('nav').first.get_by_role('button',name=label,exact=True).click()
        expect(page.get_by_role('heading',name=heading,exact=True)).to_be_visible()
    page.locator('nav').first.get_by_role('button',name='Снайпер',exact=True).click()
    expect(page.get_by_text('Скопійовано!',exact=False)).to_have_count(0)
    page.get_by_role('button',name='Кіл-фрази',exact=False).first.click()
    page.get_by_role('button',name='💸 Агресивний торг',exact=True).click()
    expect(page.locator('textarea')).to_be_visible()
    assert 'Вітаю' in page.locator('textarea').input_value()
    page.screenshot(path='desktop-smoke.png',full_page=True)
    page.set_viewport_size({'width':390,'height':844})
    page.locator('nav').last.get_by_role('button',name='Головна',exact=True).click()
    expect(page.get_by_role('heading',name='Дашборд',exact=True)).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'Mobile horizontal overflow'
    page.screenshot(path='mobile-smoke.png',full_page=True)
    assert not errors, errors
    print('PASS: login, six pages, killer message, desktop/mobile layouts; no browser errors')
    browser.close()

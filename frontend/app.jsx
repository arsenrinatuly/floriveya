import astanaFlorists from './astana-florists.json';
import React, { useEffect, useEffectEvent, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { formatLocale, languages, languageHref, locale, t } from './i18n.js';

const pageNode = document.querySelector('#store-page');
const page = pageNode ? JSON.parse(pageNode.textContent) : null;
const money = (price) => new Intl.NumberFormat(formatLocale).format(price) + ' ₸';

async function api(path, options = {}) {
  const headers = { Accept: 'application/json' };
  let body = options.body;
  if (options.method === 'POST') {
    const cookie = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    if (cookie) headers['X-CSRFToken'] = decodeURIComponent(cookie[1]);
    if (!(body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(body || {});
    }
  }
  const response = await fetch('/api/' + path, { ...options, headers, body });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.error || t("Не удалось выполнить запрос. Попробуйте ещё раз."));
    error.status = response.status;
    error.fields = data.fields;
    throw error;
  }
  return data;
}

function Brand() {
  return <a href="/" className="brand" aria-label={t("Флоривея, главная")}><img src="/static/assets/logo.svg" alt="" />флоривея</a>;
}

function LanguageSwitch() {
  const menu = useRef(null);
  const summary = useRef(null);
  useEffect(() => {
    function dismiss(event) {
      if (menu.current?.open && !menu.current.contains(event.target)) menu.current.open = false;
    }
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, []);
  return <details ref={menu} className="language-switch" onKeyDown={(event) => {
    if (event.key === 'Escape' && menu.current.open) {
      menu.current.open = false;
      summary.current.focus();
    }
  }}>
    <summary ref={summary} aria-label={t('Язык сайта')}>
      <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
        <circle cx="12" cy="12" r="9" /><ellipse cx="12" cy="12" rx="4" ry="9" /><path d="M3 12h18" />
      </svg>
      <span aria-hidden="true">{languages.find(({ code }) => code === locale)?.short}</span>
    </summary>
    <ul>{languages.map(({ code, name }) => <li key={code}>
      <a href={languageHref(code)} lang={code} hrefLang={code} aria-current={code === locale ? 'true' : undefined}>{name}</a>
    </li>)}</ul>
  </details>;
}

function ShopBadge({ shop }) {
  return <span className="seller">
    {shop.logo ? <img className="shop-mark" src={shop.logo} alt="" /> :
      <span className="shop-mark rose" aria-hidden="true">{shop.name.slice(0, 1)}</span>}
    {shop.name}
  </span>;
}

function Modal({ children, onClose, wide }) {
  const ref = useRef(null);
  useEffect(() => { ref.current.showModal(); }, []);
  return <dialog ref={ref} className={wide ? 'wide' : ''} aria-labelledby="modal-title"
    onCancel={(event) => { event.preventDefault(); onClose(); }}
    onClick={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <button type="button" className="close" aria-label={t("Закрыть")} onClick={onClose}>×</button>
    {children}
  </dialog>;
}

function Panel({ title, children }) {
  return <div className="dialog-content"><h2 id="modal-title">{title}</h2>{children}</div>;
}

function Loader({ label = t("Загрузка"), block = false }) {
  return <span className={block ? 'loader-block' : 'loader-inline'} role="status" aria-label={label}>
    <span className="flower-loader" aria-hidden="true">{Array.from({ length: 6 }, (_, index) =>
      <i key={index} style={{ '--petal': index }} />)}</span>
  </span>;
}

function PendingLabel({ busy, children }) {
  return <span className="pending-label">
    <span className={busy ? 'pending-hidden' : undefined}>{children}</span>
    {busy && <Loader />}
  </span>;
}

function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const pending = useRef(false);
  async function run(action) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError('');
    try { await action(); }
    catch (failure) { setError(failure.message); }
    finally { pending.current = false; setBusy(false); }
  }
  return { run, busy, error };
}

function ErrorText({ error }) {
  return error && <p className="form-error" role="alert">{error}</p>;
}

function PasswordField({ label, name, autoComplete, minLength, error, onBlur, onInput }) {
  const [shown, setShown] = useState(false);
  return <div className="password-field">
    <label>{label}<input name={name} type={shown ? 'text' : 'password'} autoComplete={autoComplete}
      minLength={minLength} maxLength={128} required onBlur={onBlur} onInput={onInput}
      aria-invalid={Boolean(error)} aria-describedby={error ? name + '-error' : undefined} /></label>
    <button type="button" className="password-toggle" aria-label={(shown ? t("Скрыть") : t("Показать")) + ' · ' + label}
      onClick={() => setShown(!shown)}>{shown ? t("Скрыть") : t("Показать")}</button>
  </div>;
}

function AuthForm({ mode, onUser, onSwitch }) {
  const { run, busy, error } = useAction();
  const signup = mode === 'signup';
  const [fields, setFields] = useState({});
  function validate(name, value) {
    if (name === 'phone') {
      const digits = value.replace(/[^0-9]/g, '').replace(/^8/, '7');
      if (!/^\+?[0-9 ()-]+$/.test(value.trim()) || (value.trim().startsWith('+') && !value.trim().startsWith('+7')) || !/^7[67][0-9]{9}$/.test(digits)) {
        return t("Введите казахстанский номер в формате +7 700 000 00 00.");
      }
    }
    if (name === 'password') {
      if (!value || value.length > 128) return t("Введите пароль длиной до 128 символов.");
      if (signup && (value.length < 8 || /^[0-9]+$/.test(value))) return t("Нужно от 8 символов. Добавьте буквы или специальные символы.");
    }
    return '';
  }
  function touch(name, value) { setFields((current) => ({ ...current, [name]: validate(name, value) })); }
  function clear(name) { setFields((current) => ({ ...current, [name]: '' })); }
  return <Panel title={signup ? t("Регистрация") : t("Вход")}>
    <form className="field-form" onSubmit={(event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const body = Object.fromEntries(new FormData(form));
      const validation = { phone: validate('phone', body.phone), password: validate('password', body.password) };
      setFields(validation);
      const first = Object.keys(validation).find((key) => validation[key]);
      if (first) { form.elements[first].focus(); return; }
      if (signup) body.acceptedTerms = body.acceptedTerms === 'on';
      run(async () => {
        try { onUser((await api('account/' + mode + '/', { method: 'POST', body })).user); }
        catch (failure) {
          if (!failure.fields) throw failure;
          setFields(failure.fields);
          form.elements[Object.keys(failure.fields)[0]]?.focus();
        }
      });
    }}>
      {signup && <label>{t("Имя")}<input name="name" autoComplete="given-name" maxLength={60} required /></label>}
      <label>{t("Телефон")}<input name="phone" type="tel" autoComplete="username" placeholder="+7 700 000 00 00" maxLength={22} required
        onInput={() => clear('phone')} onBlur={(event) => touch('phone', event.target.value)}
        aria-invalid={Boolean(fields.phone)} aria-describedby={fields.phone ? 'phone-error' : undefined} /></label>
      {fields.phone && <p id="phone-error" className="field-error" role="alert">{fields.phone}</p>}
      <PasswordField label={t("Пароль")} name="password" autoComplete={signup ? 'new-password' : 'current-password'}
        error={fields.password} onInput={() => clear('password')} onBlur={(event) => touch('password', event.target.value)} />
      {fields.password ? <p id="password-error" className="field-error" role="alert">{fields.password}</p> :
        signup && <p className="dialog-note">{t("От 8 символов.")}</p>}
      {signup && <div className="legal-consent">
        <input id="accept-terms" name="acceptedTerms" type="checkbox" required />
        <div><label htmlFor="accept-terms">{t("Принимаю условия использования и соглашаюсь на обработку персональных данных.")}</label>
          <p><a href="/terms/" target="_blank" rel="noopener">{t("Пользовательское соглашение")}</a> · <a href="/privacy/" target="_blank" rel="noopener">{t("Политика конфиденциальности")}</a></p></div>
      </div>}
      <ErrorText error={error} />
      <button disabled={busy} className="button primary"><PendingLabel busy={busy}>{signup ? t("Создать аккаунт") : t("Войти")}</PendingLabel></button>
      <button type="button" className="text-button" onClick={() => onSwitch(signup ? 'login' : 'signup')}>
        {signup ? t("Уже есть аккаунт? Войти") : t("Впервые здесь? Зарегистрироваться")}
      </button>
    </form>
  </Panel>;
}

function Profile({ user, onLogout }) {
  const { run, busy, error } = useAction();
  const [saved, setSaved] = useState(false);
  return <Panel title={t("Аккаунт")}>
    <p>{user.sharedTestAccount ? t("Аккаунт витрины") : user.name} · {user.phone}</p>
    {!user.seller && !user.sharedTestAccount && <p><a className="store-link" href="/seller/">{t("Подключить магазин")}</a></p>}
    {!user.sharedTestAccount && <details className="recipient-fields">
      <summary>{t("Изменить пароль")}</summary>
      <form className="field-form" onChange={() => setSaved(false)} onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const values = Object.fromEntries(new FormData(form));
        setSaved(false);
        run(async () => {
          await api('account/password/', { method: 'POST', body: values });
          form.reset();
          setSaved(true);
        });
      }}>
        <PasswordField label={t("Текущий пароль")} name="currentPassword" autoComplete="current-password" />
        <PasswordField label={t("Новый пароль")} name="password" autoComplete="new-password" minLength={8} />
        {saved && <p role="status">{t("Пароль обновлён.")}</p>}
        <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Сохранить пароль")}</PendingLabel></button>
      </form>
    </details>}
    <ErrorText error={error} />
    <button type="button" className="button outline action-spaced" disabled={busy} onClick={() => run(async () => {
      await api('account/logout/', { method: 'POST' });
      onLogout();
    })}><PendingLabel busy={busy}>{t("Выйти")}</PendingLabel></button>
  </Panel>;
}

function citySearchKey(value) {
  return (value ?? '').normalize('NFC').toLocaleLowerCase('ru').replace(/ё/g, 'е').replace(/[\s‐‑–—.\-]+/g, '');
}

function findCities(cities, search) {
  const query = citySearchKey(search);
  return cities.filter((city) => [city.name, city.name_ru, city.name_kk, city.region]
    .some((value) => citySearchKey(value).includes(query)));
}

function CityPicker({ cities, onSelect }) {
  const [search, setSearch] = useState('');
  const found = findCities(cities, search).sort((first, second) =>
    Number(Boolean(second.has_offers)) - Number(Boolean(first.has_offers)) || first.name.localeCompare(second.name, formatLocale));
  return <Panel title={t("Ваш город")}>
    <label className="field-form">{t("Поиск города")}<input type="search" value={search} onChange={(event) => setSearch(event.target.value)}
      placeholder={t("Например, Алматы или Өскемен")} /></label>
    <div className="city-list city-results">
      {found.map((city) => <button type="button" key={city.id} className="button outline" aria-label={city.name}
        onClick={() => onSelect(city.id)}>
        <span>{city.name}</span>{city.region && <small>{city.region}</small>}
      </button>)}
    </div>
    {!found.length && <p role="status">{t("Город не найден. Проверьте название.")}</p>}
  </Panel>;
}

function CitySelect({ cities }) {
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState('');
  const found = findCities(cities, search);
  const remaining = cities.find((city) => String(city.id) === selected);
  const options = remaining && !found.includes(remaining) ? [remaining, ...found] : found;
  return <>
    <label>{t("Поиск города")}<input type="search" value={search} onChange={(event) => setSearch(event.target.value)}
      placeholder={t("Русское или казахское название")} /></label>
    <label>{t("Город")}<select name="city" value={selected} onChange={(event) => setSelected(event.target.value)} required>
      <option value="" disabled>{t("Выберите город")}</option>
      {options.map((city) => <option key={city.id} value={city.id}>{city.name}{city.region && ' · ' + city.region}</option>)}
    </select></label>
    {!found.length && <p className="dialog-note" role="status">{t("Город не найден. Проверьте название.")}</p>}
  </>;
}

function DeliverySummary({ price, fee, terms }) {
  const fixed = fee != null;
  return <div className="delivery-summary">
    <dl>
      <div><dt>{t("Доставка")}</dt><dd>{fixed ? (fee === 0 ? t("Бесплатно") : money(fee)) : t("Магазин уточнит")}</dd></div>
      {fixed && <div className="delivery-total"><dt>{t("Итого")}</dt><dd>{money(price + fee)}</dd></div>}
    </dl>
    {terms && <p>{terms}</p>}
  </div>;
}

const deliveryDate = new Intl.DateTimeFormat(formatLocale, { day: 'numeric', month: 'short', timeZone: 'UTC' });

function dateLabel(date) {
  return deliveryDate.format(new Date(date + 'T12:00:00Z'));
}

function slotLabel(slot) {
  return slot.start + '–' + slot.end;
}

function DeliveryOptions({ slots }) {
  const [day, setDay] = useState('');
  const dates = [...new Map(slots?.map((slot) => [slot.date, slot.day])).entries()];
  if (!dates.length) return null;
  return <fieldset className="booking-options">
    <legend>{t("Когда доставить?")}</legend>
    <div className="booking-fields">
      <label>{t("Дата доставки")}
        <select value={day} onChange={(event) => setDay(event.target.value)}>
          <option value="">{t("Выбрать дату")}</option>
          {dates.map(([date, offset]) => <option key={date} value={date}>
            {offset === 0 ? t("Сегодня") + ' · ' : offset === 1 ? t("Завтра") + ' · ' : ''}{dateLabel(date)}
          </option>)}
        </select>
      </label>
      <label>{t("Время доставки")}
        <select name="deliverySlot" key={day} required={Boolean(day)} disabled={!day}>
          <option value="">{t("Выбрать интервал")}</option>
          {slots.filter((slot) => slot.date === day).map((slot) => <option key={slot.id} value={slot.id}>{slotLabel(slot)}</option>)}
        </select>
      </label>
    </div>
    <p className="dialog-note">{t("Магазин подтвердит время после получения заказа.")}</p>
  </fieldset>;
}

function GiftMark() {
  return <img className="gift-mark" src="/static/assets/gift-mark.svg" alt="" aria-hidden="true"
    width="28" height="28" draggable={false} />;
}

function Checkout({ item, cart, user, onAuth, onOrder, publicDemo, unavailable, onPriceChange }) {
  const { run, busy, error } = useAction();
  const shop = cart?.shop ?? item?.shop;
  const requestId = useRef(null);
  return <>
      {user ? <form className="field-form" onSubmit={(event) => {
        event.preventDefault();
        const values = Object.fromEntries(new FormData(event.currentTarget));
        requestId.current ??= crypto.randomUUID();
        run(async () => {
          const purchase = cart ? {
            items: cart.lines.map(({ product, quantity }) => ({ product, quantity })),
            quote: { price: cart.price, deliveryFee: cart.shop.deliveryFee ?? null, items: cart.lines },
          } : { product: item.id, quote: { price: item.price, deliveryFee: item.shop.deliveryFee ?? null } };
          let order;
          try {
            ({ order } = await api('orders/', {
              method: 'POST', body: { ...values, ...purchase, requestId: requestId.current },
            }));
          } catch (failure) {
            if (failure.status === 409) onPriceChange?.();
            throw failure;
          }
          requestId.current = null;
          onOrder(order, cart ? (order.items ?? cart.lines) : null);
        });
      }}>
        {publicDemo ? <p>{t("Заказ сохраняется без списания средств и отправки в доставку.")}</p> : <>
        <label>{t("Телефон для счёта")}<input name="phone" type="tel" maxLength={22} defaultValue={user.phone} required /></label>
        <label>{t("Адрес доставки")}<input name="address" autoComplete="street-address" minLength={4} maxLength={250} required /></label>
        <details className="recipient-fields">
          <summary>{t("Подарок для другого человека")}</summary>
          <label>{t("Имя получателя")}<input name="recipientName" maxLength={80} /></label>
          <label>{t("Телефон получателя")}<input name="recipientPhone" type="tel" maxLength={22} /></label>
        </details>
        <label>{t("Комментарий к заказу")}<textarea name="note" maxLength={500} rows={2} /></label>
        <p className="dialog-note">{t("Магазин получит заказ и выставит счёт по указанному номеру.")}</p></>}
        <DeliveryOptions slots={shop?.deliverySlots} />
        <details className="gift-details">
          <summary>{t("Добавить текст для открытки")}</summary>
          <label>{t("Текст открытки")}<textarea name="postcard" rows={3} maxLength={250} placeholder={t("Напишите пожелание получателю")} /></label>
        </details>
        <ErrorText error={error} />
        <button className="button primary" disabled={busy || unavailable}><PendingLabel busy={busy}>{t("Оформить заказ")}</PendingLabel></button>
      </form> : <button className="button primary action-spaced" onClick={onAuth} disabled={unavailable}>{t("Войти для заказа")}</button>}
  </>;
}

const cartKey = 'floriveya-cart';

function readCart() {
  try {
    const saved = JSON.parse(localStorage.getItem(cartKey));
    if (!Array.isArray(saved)) return [];
    const seen = new Set();
    return saved.filter((row) => {
      if (!Number.isSafeInteger(row?.id) || row.id < 1 || seen.has(row.id)
        || !Number.isSafeInteger(row.shop?.id) || typeof row.shop.name !== 'string' || typeof row.title !== 'string'
        || !Number.isInteger(row.quantity) || row.quantity < 1 || row.quantity > 10) return false;
      seen.add(row.id);
      return true;
    }).slice(0, 20);
  } catch {
    return [];
  }
}

function Cart({ rows, shopId, selectShop, setQuantity, openLogin, notice, checkout }) {
  const [products, setProducts] = useState(null);
  const [retry, setRetry] = useState(0);
  const [failure, setFailure] = useState('');
  const ids = rows.map((row) => row.id).join(',');
  useEffect(() => {
    if (!ids) return;
    const controller = new AbortController();
    setFailure('');
    api('cart/products/?ids=' + ids, { signal: controller.signal })
      .then(({ products }) => { if (!controller.signal.aborted) setProducts({ ids, retry, items: products }); })
      .catch((error) => { if (!controller.signal.aborted) setFailure(error.message); });
    return () => controller.abort();
  }, [ids, retry]);

  const shops = [...new Map(rows.map((row) => [row.shop.id, row.shop])).values()];
  const selected = shops.find((shop) => shop.id === shopId) ?? shops[0];
  const pending = products?.ids !== ids || products?.retry !== retry;
  const group = rows.filter((row) => row.shop.id === selected?.id);
  const current = new Map(products?.items.map((item) => [item.id, item]));
  const lines = group.flatMap((row) => {
    const item = current.get(row.id);
    return item?.shop.id === selected?.id ? [{ product: item.id, quantity: row.quantity, unitPrice: item.price }] : [];
  });
  const shop = current.get(lines[0]?.product)?.shop;
  const exceedsStock = group.some((row) => row.quantity > (current.get(row.id)?.stock ?? 10));
  const subtotal = lines.reduce((sum, row) => sum + row.quantity * row.unitPrice, 0);
  const recheck = () => setRetry((value) => value + 1);

  return <Panel title={t("Корзина")}>
    {notice && <p role="status">{notice}</p>}
    {!rows.length ? <p>{t("Корзина пока пуста.")}</p> : <>
      {shops.length > 1 ? <label className="order-filter">{t("Магазин")}<select value={selected.id} onChange={(event) => selectShop(Number(event.target.value))}>
        {shops.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}{entry.city && ' · ' + entry.city}</option>)}
      </select></label> : <ShopBadge shop={selected} />}
      <ul className="cart-lines">{group.map((row) => {
        const item = current.get(row.id);
        return <li key={row.id} className="cart-line">
          {item?.image && <img src={item.image} alt="" />}
          <div><a href={'/products/' + row.id + '/'}>{item?.title ?? row.title}</a>
            <p>{item ? money(item.price * row.quantity) : !pending && t("Товар недоступен")}</p>
            {!pending && item?.stock != null && row.quantity > item.stock &&
              <p className="stock-note">{item.stock === 0 ? t("Нет в наличии") : t("Доступно: ") + item.stock}</p>}
          </div>
          <div className="cart-quantity">
            <button type="button" aria-label={t("Уменьшить количество · ") + row.title} disabled={row.quantity === 1} onClick={() => setQuantity(row.id, row.quantity - 1)}>−</button>
            <span aria-label={t("Количество")}>{row.quantity}</span>
            <button type="button" aria-label={t("Увеличить количество · ") + row.title} disabled={pending || !item || row.quantity >= (item.stock ?? 10)} onClick={() => setQuantity(row.id, row.quantity + 1)}>+</button>
          </div>
          <button type="button" className="cart-remove" aria-label={t("Удалить · ") + row.title} onClick={() => setQuantity(row.id, 0)}>×</button>
        </li>;
      })}</ul>
      {failure ? <><ErrorText error={failure} /><button className="button outline" onClick={recheck}>{t("Повторить")}</button></> :
        pending && <Loader block label={t("Загрузка корзины")} />}
      {shop && <>
        {!pending && exceedsStock && <p>{t("Измените количество или уберите товары, которых нет в наличии.")}</p>}
        <p className="cart-subtotal">{t("Товары")} <strong>{money(subtotal)}</strong></p>
        <DeliverySummary price={subtotal} fee={shop.deliveryFee} terms={shop.deliveryTerms} />
        {!pending && lines.length !== group.length && <p>{t("Уберите недоступные товары, чтобы оформить заказ.")}</p>}
        <Checkout key={selected.id} {...checkout} onAuth={openLogin} onPriceChange={recheck}
          unavailable={pending || Boolean(failure) || exceedsStock || lines.length !== group.length} cart={{ lines, shop, price: subtotal }} />
      </>}
    </>}
  </Panel>;
}

const orderDate = new Intl.DateTimeFormat(formatLocale, {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Almaty',
});

function CancelOrder({ onCancel, busy, invoice }) {
  const [confirm, setConfirm] = useState(false);
  return <div className="order-cancel">
    {confirm ? <>
      <p>{invoice ? t("Отмените выставленный счёт в платёжной системе перед отменой заказа.") : t("Отменить этот заказ?")}</p>
      <button type="button" className="button outline" disabled={busy} onClick={onCancel}>
        <PendingLabel busy={busy}>{t("Да, отменить")}</PendingLabel>
      </button>
      <button type="button" className="button outline" disabled={busy} onClick={() => setConfirm(false)}>{t("Назад")}</button>
    </> : <button type="button" className="button outline" disabled={busy} onClick={() => setConfirm(true)}>{t("Отменить заказ")}</button>}
  </div>;
}

function OrderRow({ order, children, focused }) {
  return <article id={focused ? "focused-order" : undefined} className={focused ? "order-row focused-order" : "order-row"}>
    <div className="order-head"><h3>{order.items?.length > 1 ? t("Заказ · ") + order.items[0].title : order.title}</h3>
      <span className="status" data-status={order.status} aria-live="polite">{order.statusLabel}</span>
    </div>
    <p>№ {order.id.slice(0, 8).toUpperCase()} · {order.city} · {money(order.price)}</p>
    {order.status === 'new' && order.invoiceDueAt && <p className="dialog-note">{t("Счёт до")} <time dateTime={order.invoiceDueAt}>{orderDate.format(new Date(order.invoiceDueAt))}</time>
    </p>}
    {(order.deliveryFee != null || order.deliveryTerms) &&
      <DeliverySummary price={order.price} fee={order.deliveryFee} terms={order.deliveryTerms} />}
    <ShopBadge shop={order.shop} />
    {order.items?.length > 0 && <ul className="order-items">{order.items.map((item) => <li key={item.product}>
      <span>{item.title} × {item.quantity}</span><span>{money(item.unitPrice * item.quantity)}</span>
    </li>)}</ul>}
    {order.address && <p>{t("Адрес доставки ·")} {order.address}</p>}
    {order.preview && <p className="dialog-note">{t("Без списания средств и доставки.")}</p>}
    {(order.recipientName || order.recipientPhone) &&
      <p>{t("Получатель ·")} {[order.recipientName, order.recipientPhone].filter(Boolean).join(' · ')}</p>}
    {order.deliverySlot && <p>{t("Желаемое время доставки ·")} {dateLabel(order.deliverySlot.slice(0, 10))}, {order.deliverySlot.slice(11).replace('-', '–')}</p>}
    {order.postcard && <div className="order-postcard"><h4>{t("Текст открытки")}</h4><p>{order.postcard}</p></div>}
    {order.bouquetPhoto && <details className="order-photo">
      <summary>{t("Фото собранного букета")}</summary>
      <img src={order.bouquetPhoto} alt={t("Букет, собранный магазином для этого заказа")} loading="lazy" />
    </details>}
    {order.note && <p>{t("Комментарий ·")} {order.note}</p>}
    {order.phone && <p>{t("Телефон для счёта ·")} {order.phone}</p>}
    {order.invoice && <p className="invoice-reference">{t("Счёт ·")} {order.status === 'invoiced' && order.invoice.startsWith('https://') ?
      <a href={order.invoice} target="_blank" rel="noopener noreferrer">{t("Открыть счёт")}</a> : order.invoice}</p>}
    <details className="order-history"><summary>{t("История заказа")}</summary>
      <ol>{order.history?.map(({ label, at }) => <li key={label}>
        <span>{label}</span><time dateTime={at}>{orderDate.format(new Date(at))}</time>
      </li>)}</ol>
    </details>
    {children}
  </article>;
}

function mergeOrderSnapshot(current, fresh) {
  const byId = new Map(current?.map((order) => [order.id, order]));
  return fresh.map((order) => {
    const existing = byId.get(order.id);
    const previousEvents = existing?.history?.length ?? 0;
    const events = order.history?.length ?? 0;
    const newerPhoto = previousEvents === events && (existing?.bouquetPhotoAt ?? '') > (order.bouquetPhotoAt ?? '');
    if (previousEvents > events || newerPhoto) return existing;
    if (existing?.review && !order.review) return { ...order, review: existing.review };
    return order;
  });
}

function usePolling(path, onData, interval = 12000) {
  const receive = useEffectEvent((source, data) => {
    if (source === path) onData(data);
  });
  useEffect(() => {
    if (!path) return;
    let timer;
    let inFlight;
    let stopped = false;
    let unavailable = false;

    function schedule(delay) {
      clearTimeout(timer);
      if (!stopped && !unavailable && !document.hidden && navigator.onLine) {
        timer = setTimeout(update, delay);
      }
    }

    async function update() {
      const request = new AbortController();
      inFlight = request;
      let delay = interval;
      const timeout = setTimeout(() => request.abort(), 15000);
      try {
        const data = await api(path, { signal: request.signal });
        if (!request.signal.aborted) receive(path, data);
      } catch (error) {
        delay = 30000;
        unavailable = [401, 403, 404].includes(error.status);
      } finally {
        clearTimeout(timeout);
        if (inFlight === request) inFlight = undefined;
        schedule(delay);
      }
    }

    function onResume() {
      if (!inFlight) schedule(0);
    }

    schedule(interval);
    window.addEventListener('online', onResume);
    document.addEventListener('visibilitychange', onResume);
    return () => {
      stopped = true;
      clearTimeout(timer);
      inFlight?.abort();
      window.removeEventListener('online', onResume);
      document.removeEventListener('visibilitychange', onResume);
    };
  }, [path, interval]);
}

const orderLink = new URLSearchParams(location.search).get('order');
const linkedOrder = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(orderLink ?? '') ? orderLink.toLowerCase() : null;
const notificationPath = 'notifications/';

function NotificationBell({ onOpen, unread }) {
  return <button type="button" className="notice-bell" onClick={onOpen}
    aria-label={t("Уведомления") + (unread ? ' · ' + unread : '')}>
    <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 8a6 6 0 0 0-12 0c0 7-2 7-2 9h16c0-2-2-2-2-9m-8 12a2 2 0 0 0 4 0" />
    </svg>
    {unread > 0 && <span aria-hidden="true">{unread}</span>}
  </button>;
}

function Notifications({ data, refresh, onRead }) {
  const { run, busy, error } = useAction();
  return <Panel title={t("Уведомления")}>
    <ErrorText error={error} />
    {data ? <>
      <div className="notice-list">
        {data.items.map((entry) => <a key={entry.order + entry.label + entry.at}
          className="notice-item" data-unread={entry.unread}
          href={(entry.seller ? '/seller/' : '/') + '?order=' + entry.order}>
          <span><strong>{entry.label}</strong><small>{entry.shop} · № {entry.order.slice(0, 8).toUpperCase()}</small></span>
          <time dateTime={entry.at}>{orderDate.format(new Date(entry.at))}</time>
        </a>)}
        {!data.items.length && <p>{t("Уведомлений пока нет.")}</p>}
      </div>
      {data.items.some((entry) => entry.unread) &&
        <button type="button" className="button outline action-spaced" disabled={busy} onClick={() => run(async () => {
          const body = new FormData();
          body.set('through', data.observedAt);
          await api(notificationPath, { method: 'POST', body });
          onRead(data.observedAt);
        })}>{t("Отметить всё прочитанным")}</button>}
    </> : <button type="button" className="button outline" disabled={busy} onClick={() => run(refresh)}>{t("Обновить")}</button>}
  </Panel>;
}

const buyerNextSteps = {
  new: 'Магазин готовит счёт. Он отправит его на номер, указанный в заказе.',
  invoiced: 'Оплатите счёт, который выставил магазин. После оплаты магазин подтвердит заказ.',
  confirmed: 'Магазин подтвердил оплату и подготовит заказ к доставке.',
  preparing: 'Магазин собирает ваш заказ.',
  delivering: 'Ожидайте доставку. Магазин свяжется с получателем при необходимости.',
  delivered: 'Заказ вручён. Вы можете оставить отзыв о магазине.',
  cancelled: 'Заказ отменён.',
  expired: 'Срок ожидания счёта истёк. Вы можете оформить новый заказ.',
};

function BuyerNextStep({ order }) {
  const message = buyerNextSteps[order.status];
  return message && <div className="buyer-next-step">
    <strong>{t("Что дальше")}</strong>
    <p>{t(message)}</p>
    {['new', 'invoiced'].includes(order.status) && order.invoicePhone &&
      <p>{t("Телефон для счёта ·")} {order.invoicePhone}</p>}
  </div>;
}

function BuyerReview({ order, onSaved }) {
  const { run, busy, error } = useAction();
  const [open, setOpen] = useState(false);
  return <div className="buyer-review">
    {order.review && <p>{t("Ваша оценка")} · <strong>{order.review.rating}/5</strong></p>}
    {!open ? <button type="button" className="button outline" onClick={() => setOpen(true)}>
      {t(order.review ? "Изменить отзыв" : "Оставить отзыв")}
    </button> : <form className="field-form" onSubmit={(event) => {
      event.preventDefault();
      const body = new FormData(event.currentTarget);
      const image = body.get('image');
      if (!image?.size) body.delete('image');
      run(async () => {
        if (image?.size > 4000000) throw new Error(t("Размер фотографии должен быть до 4 МБ."));
        const { review } = await api('orders/' + order.id + '/review/', { method: 'POST', body });
        onSaved(order.id, review);
        setOpen(false);
      });
    }}>
      <label>{t("Оценка")}<select name="rating" defaultValue={order.review?.rating ?? ''} required>
        <option value="" disabled>{t("Выберите оценку")}</option>
        {[5, 4, 3, 2, 1].map((rating) => <option key={rating} value={rating}>{rating}/5</option>)}
      </select></label>
      <label>{t("Отзыв")}<textarea name="comment" rows={3} maxLength={800} defaultValue={order.review?.comment} /></label>
      <label>{t("Фото к отзыву")}<input type="file" name="image" accept="image/jpeg,image/png,image/webp" /></label>
      {order.review?.photo && <label className="check"><input type="checkbox" name="remove_photo" value="1" /> {t("Убрать фото")}</label>}
      <p className="dialog-note">{t("Отзыв и фото будут опубликованы на странице магазина.")}</p>
      <ErrorText error={error} />
      <div className="action-group">
        <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Сохранить отзыв")}</PendingLabel></button>
        <button type="button" className="button outline" disabled={busy} onClick={() => setOpen(false)}>{t("Закрыть")}</button>
      </div>
    </form>}
  </div>;
}

function Orders({ created, focusId }) {
  const [orders, setOrders] = useState(created ? [created] : null);
  const { run, busy, error } = useAction();
  function replaceOrders(fresh) { setOrders((current) => mergeOrderSnapshot(current, fresh)); }
  function refresh() { return run(async () => replaceOrders((await api('orders/')).orders)); }
  useEffect(() => { refresh(); }, []);
  usePolling('orders/', ({ orders: fresh }) => replaceOrders(fresh));
  const hasFocused = orders?.some((order) => order.id === focusId);
  useEffect(() => {
    if (hasFocused) document.getElementById('focused-order')?.scrollIntoView({ block: 'nearest' });
  }, [hasFocused, focusId]);
  return <Panel title={t("Мои заказы")}>
    {created && <p role="status">{t("Заказ оформлен.")}</p>}
    <ErrorText error={error} />
    {orders?.map((order) => <OrderRow key={order.id} order={order} focused={order.id === focusId}>
      <BuyerNextStep order={order} />
      {order.status === 'delivered' && <BuyerReview order={order} onSaved={(id, review) =>
        setOrders((current) => current.map((entry) => entry.id === id ? { ...entry, review } : entry))} />}
      {order.status === 'new' && <CancelOrder busy={busy} onCancel={() => run(async () => {
        const { order: saved } = await api('orders/' + order.id + '/cancel/', { method: 'POST' });
        setOrders((current) => current.map((entry) => entry.id === saved.id ? saved : entry));
      })} />}
    </OrderRow>)}
    {orders === null && busy && <Loader block label={t("Загрузка заказов")} />}
    {orders?.length === 0 && <p>{t("У вас пока нет заказов.")}</p>}
    <button className="button outline action-spaced" disabled={busy} onClick={refresh}><PendingLabel busy={busy}>{t("Обновить статусы")}</PendingLabel></button>
  </Panel>;
}

const sellerOrderActions = {
  invoiced: { action: 'confirm', target: 'confirmed', label: t("Подтвердить оплату и заказ") },
  confirmed: { action: 'prepare', target: 'preparing', label: t("Начать сборку") },
  preparing: { action: 'dispatch', target: 'delivering', label: t("Передать в доставку") },
  delivering: { action: 'deliver', target: 'delivered', label: t("Отметить вручение") },
};

async function saveSellerOrder(orderId, action, invoice) {
  const { order } = await api('seller/orders/' + orderId + '/' + action + '/', {
    method: 'POST', body: { invoice },
  });
  return order;
}

function ShopOrder({ order, onSave, publicDemo }) {
  const { run, busy, error } = useAction();
  function submit(action, invoice) {
    run(async () => onSave(await saveSellerOrder(order.id, action, invoice)));
  }
  const next = sellerOrderActions[order.status];
  return <OrderRow order={order}>
    <ErrorText error={error} />
    {order.status === 'new' && <form className="field-form" onSubmit={(event) => {
      event.preventDefault();
      submit('invoice', new FormData(event.currentTarget).get('invoice'));
    }}>
      {publicDemo ? <p className="dialog-note">{t("Счёт сохраняется на сайте без отправки покупателю.")}</p> : <>
        <label>{t("Номер счёта или ссылка")}<input name="invoice" maxLength={200} required /></label>
        <p className="dialog-note">{t("Сначала выставьте счёт покупателю по телефону через вашу платёжную систему.")}</p>
      </>}
      <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Отметить счёт выставленным")}</PendingLabel></button>
    </form>}
    {order.status === 'preparing' && <details className="gift-details">
      <summary>{order.bouquetPhoto ? t("Заменить фото букета") : t("Добавить фото букета")}</summary>
      <form className="field-form" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const body = new FormData(form);
        run(async () => {
          if (body.get('image').size > 4_000_000) throw new Error(t("Размер фотографии должен быть до 4 МБ."));
          const data = await api('seller/orders/' + order.id + '/bouquet-photo/', { method: 'POST', body });
          form.reset();
          onSave(data.order);
        });
      }}>
        <label>{t("Фотография букета")}<input name="image" type="file" accept="image/jpeg,image/png,image/webp" required /></label>
        <p className="dialog-note">{t("JPG, PNG или WebP, до 4 МБ. Фото появится у покупателя в заказе.")}</p>
        <button className="button outline" disabled={busy}><PendingLabel busy={busy}>{t("Сохранить фото")}</PendingLabel></button>
      </form>
    </details>}
    {order.status === 'invoiced' && <p className="dialog-note">{t("Подтвердите заказ после поступления денег.")}</p>}
    {next && <button type="button" className="button primary" disabled={busy} onClick={() => submit(next.action)}>
      <PendingLabel busy={busy}>{next.label}</PendingLabel>
    </button>}
    {['new', 'invoiced'].includes(order.status) &&
      <CancelOrder busy={busy} invoice={order.status === 'invoiced' && !publicDemo} onCancel={() => submit('cancel')} />}
  </OrderRow>;
}

const socialProfiles = [
  { id: 'instagram', label: 'Instagram', example: 'https://www.instagram.com/shop.name/' },
  { id: 'tiktok', label: 'TikTok', example: 'https://www.tiktok.com/@shop.name' },
  { id: 'telegram', label: 'Telegram', example: 'https://t.me/shop_name' },
  { id: 'whatsapp', label: 'WhatsApp', example: 'https://wa.me/77001234567' },
];

function ShopSocialEditor({ shop, onSave }) {
  const { run, busy, error } = useAction();
  const [links, setLinks] = useState(shop.socialLinks ?? {});
  const [saved, setSaved] = useState(false);
  return <form className="field-form editor shop-social-editor" onSubmit={(event) => {
    event.preventDefault();
    run(async () => {
      const { shop: updated } = await api('seller/shops/' + shop.id + '/social-links/', {
        method: 'POST', body: { socialLinks: links },
      });
      setLinks(updated.socialLinks);
      onSave(updated);
      setSaved(true);
    });
  }}>
    <h2>{t("Соцсети магазина")}</h2>
    <p className="dialog-note">{t("Заполненные ссылки появятся на странице магазина.")}</p>
    {socialProfiles.map(({ id, label, example }) => <label key={id}>{label}
      <input name={id} type="url" autoComplete="off" maxLength={300} placeholder={example}
        value={links[id] ?? ''} onChange={(event) => {
          setLinks({ ...links, [id]: event.target.value });
          setSaved(false);
        }} />
    </label>)}
    <ErrorText error={error} />
    {saved && <p role="status">{t("Ссылки сохранены.")}</p>}
    <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Сохранить ссылки")}</PendingLabel></button>
  </form>;
}

function ColorDot({ id }) {
  return <span className="color-dot" data-color={id} aria-hidden="true" />;
}

function ProductEditor({ shop, product, categories, occasions, colors, onSave }) {
  const { run, busy, error } = useAction();
  const [uploadError, setUploadError] = useState('');
  const [sourceLanguage, setSourceLanguage] = useState(product?.sourceLanguage ?? locale);
  return <form className="field-form editor" onSubmit={(event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = new FormData(form);
    const originalStock = String(product?.stock ?? '');
    if (body.get('stock') === originalStock) body.delete('stock');
    else body.set('stock_before', originalStock);
    for (const field of ['image', 'photos']) {
      const files = body.getAll(field).filter((file) => file.size);
      body.delete(field);
      files.forEach((file) => body.append(field, file));
    }
    const size = [...body.getAll('image'), ...body.getAll('photos')].reduce((total, file) => total + file.size, 0);
    if (size > 4000000) {
      setUploadError(t("Размер файлов за одно сохранение должен быть не больше 4 МБ."));
      return;
    }
    setUploadError('');
    const path = 'seller/shops/' + shop.id + '/products/' + (product ? product.id + '/' : '');
    run(async () => onSave((await api(path, { method: 'POST', body })).product));
  }}>
    <label>{t('Язык оригинала')}<select name="source_language" value={sourceLanguage} onChange={(event) => setSourceLanguage(event.target.value)}>
      {languages.map(({ code, name }) => <option key={code} value={code} lang={code}>{name}</option>)}
    </select></label>
    <label>{t("Название")}<input name="title" maxLength={100} required defaultValue={product?.title} /></label>
    <label>{t("Описание")}<textarea name="description" maxLength={1000} rows={3} required defaultValue={product?.description} /></label>
    <details className="product-translations">
      <summary>{t('Переводы карточки')}</summary>
      <p className="dialog-note">{t('При сохранении Флоривея переводит название и описание. Ваши правки имеют приоритет.')}</p>
      {languages.filter(({ code }) => code !== sourceLanguage).map(({ code, name }) => {
        const translation = product?.translations?.[code];
        function markManual(event) {
          event.currentTarget.form.elements.namedItem('manual_' + code).checked = true;
        }
        return <fieldset key={code}>
          <legend lang={code}>{name}</legend>
          <p className="dialog-note">{t(translation?.stale ? 'Оригинал изменился. Проверьте перевод.' :
            translation?.manual ? 'Ручной перевод' : translation ? 'Автоматический перевод' : product ? 'Перевод пока недоступен. Попробуйте сохранить товар ещё раз.' : 'Перевод появится после сохранения.')}</p>
          <label>{t('Название')}<input lang={code} name={'title_' + code} maxLength={100} defaultValue={translation?.title} onChange={markManual} /></label>
          <label>{t('Описание')}<textarea lang={code} name={'description_' + code} rows={3} maxLength={1000} defaultValue={translation?.description} onChange={markManual} /></label>
          <label className="check"><input name={'manual_' + code} type="checkbox" value="1" /> {t('Сохранить эту версию вручную')}</label>
        </fieldset>;
      })}
    </details>
    <label>{t("Категория")}<select name="category" defaultValue={product?.category}>{categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select></label>
    <fieldset className="schedule-fieldset">
      <legend>{t("Поводы")}</legend>
      <input type="hidden" name="occasions_present" value="1" />
      <div className="slot-choices">
        {occasions.map(({ id, name }) => <label key={id}>
          <input name="occasions" type="checkbox" value={id} defaultChecked={product?.occasions?.includes(id)} />
          <span>{name}</span>
        </label>)}
      </div>
    </fieldset>
    <fieldset className="schedule-fieldset">
      <legend>{t("Цвета композиции")}</legend>
      <input type="hidden" name="colors_present" value="1" />
      <div className="slot-choices color-options">
        {colors.map(({ id, name }) => <label key={id}>
          <input name="colors" type="checkbox" value={id} defaultChecked={product?.colors?.includes(id)} />
          <span><ColorDot id={id} />{name}</span>
        </label>)}
      </div>
    </fieldset>
    <label>{t("Цена, ₸")}<input type="number" name="price" min={1} max={10000000} required defaultValue={product?.price} /></label>
    <label>{t("Доступно к заказу, шт.")}<input type="number" name="stock" min={0} max={1000000} step={1} defaultValue={product?.stock ?? ''} /></label>
    <p className="dialog-note">{t("0 означает, что товар закончился. Пустое поле отключает учёт остатков.")}</p>
    <label>{t("Обложка")}<input type="file" name="image" accept="image/*" /></label>
    {product?.photos?.length > 0 && <fieldset className="product-photo-editor">
      <legend>{t("Фотографии в карточке")}</legend>
      {product.photos.map((photo, index) => <label className="check" key={photo.id}>
        <img src={photo.image} alt={t("Дополнительное фото ") + (index + 1)} />
        <input type="checkbox" name="remove_photo" value={photo.id} /> {t("Убрать фото")}</label>)}
    </fieldset>}
    <label>{t("Дополнительные фотографии")}<input type="file" name="photos" accept="image/*" multiple /></label>
    <p className="dialog-note">{t("До пяти фото к обложке. До 4 МБ за одно сохранение.")}</p>
    <label className="check"><input type="checkbox" name="active" defaultChecked={product?.active ?? true} /> {t("Показывать в витрине")}</label>
    <ErrorText error={uploadError || error} />
    <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Сохранить товар")}</PendingLabel></button>
  </form>;
}

function DeliveryEditor({ shop, onSave }) {
  const { run, busy, error } = useAction();
  const [saved, setSaved] = useState(false);
  return <form className="field-form editor" onChange={() => setSaved(false)} onSubmit={(event) => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const fee = fields.get('fee');
    run(async () => {
      const data = await api('seller/shops/' + shop.id + '/delivery/', {
        method: 'POST',
        body: {
          deliveryFee: fee === '' ? null : Number(fee), deliveryTerms: fields.get('terms'),
          deliveryDays: fields.getAll('days').map(Number), deliveryWindows: fields.getAll('windows'),
        },
      });
      onSave(data.shop);
      setSaved(true);
    });
  }}>
    <h2>{t("Доставка ·")} {shop.city}</h2>
    <label>{t("Доставка, ₸")}<input type="number" name="fee" min={0} max={1000000} step={1} defaultValue={shop.deliveryFee ?? ''} /></label>
    <p className="dialog-note">{t("Укажите 0 для бесплатной доставки. Если оставить поле пустым, стоимость можно согласовать после заказа.")}</p>
    <label>{t("Условия доставки")}<textarea name="terms" rows={3} maxLength={300} defaultValue={shop.deliveryTerms ?? ''} /></label>
    <fieldset className="schedule-fieldset">
      <legend>{t("Дни доставки")}</legend>
      <div className="slot-choices">
        {[t("Пн"), t("Вт"), t("Ср"), t("Чт"), t("Пт"), t("Сб"), t("Вс")].map((day, index) => <label key={day}>
          <input name="days" type="checkbox" value={index} defaultChecked={shop.deliveryDays?.includes(index)} />
          <span>{day}</span>
        </label>)}
      </div>
    </fieldset>
    <fieldset className="schedule-fieldset">
      <legend>{t("Интервалы доставки")}</legend>
      <div className="slot-choices">
        {shop.windowOptions?.map((window) => <label key={window}>
          <input name="windows" type="checkbox" value={window} defaultChecked={shop.deliveryWindows?.includes(window)} />
          <span>{window.replace('-', '–')}</span>
        </label>)}
      </div>
    </fieldset>
    <p className="dialog-note">{t("Если дни и интервалы не заданы, покупатель согласует время с магазином.")}</p>
    <ErrorText error={error} />
    {saved && <p role="status">{t("Условия доставки сохранены.")}</p>}
    <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Сохранить доставку")}</PendingLabel></button>
  </form>;
}

function ShopApplication({ cities, user, onApproval }) {
  const [application, setApplication] = useState(undefined);
  const { run, busy, error } = useAction();
  function refresh() {
    run(async () => {
      const result = await api('seller/application/');
      if (result.user.seller) onApproval(result.user);
      else setApplication(result.application);
    });
  }
  useEffect(() => { if (!user.sharedTestAccount) refresh(); }, []);

  if (user.sharedTestAccount) return <p>{t("Для подачи заявки войдите в свой аккаунт.")}</p>;
  return <section className="shop-application">
    <ErrorText error={error} />
    {application === undefined ? (busy ? <Loader block label={t("Загрузка заявки")} /> :
      error && <button className="button outline" type="button" onClick={refresh}>{t("Повторить")}</button>) : <>
      {application && <div className="order-row">
        <div className="order-head"><h2>{application.name}</h2><span className="status" role="status">{application.statusLabel}</span></div>
        <p>{application.city}</p>
      </div>}
      {application?.status === 'pending' ? <button type="button" className="button outline" disabled={busy} onClick={refresh}>
        <PendingLabel busy={busy}>{t("Проверить статус")}</PendingLabel>
      </button> : <form className="field-form editor" onSubmit={(event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        run(async () => {
          const result = await api('seller/application/', {
            method: 'POST', body: { name: fields.get('name'), city: Number(fields.get('city')) },
          });
          setApplication(result.application);
        });
      }}>
        <h2>{t("Подключить магазин")}</h2>
        <p className="dialog-note">{t("После одобрения заявки вы сможете добавлять товары и принимать заказы.")}</p>
        <label>{t("Название магазина")}<input name="name" maxLength={100} required /></label>
        <CitySelect cities={cities} />
        <button className="button primary" disabled={busy}><PendingLabel busy={busy}>{t("Отправить заявку")}</PendingLabel></button>
      </form>}
    </>}
  </section>;
}

const activeOrderColumns = [
  ['new', t("Ожидают счёта")],
  ['invoiced', t("Ожидают оплаты")],
  ['confirmed', t("Оплачены")],
  ['preparing', t("Собираются")],
  ['delivering', t("В доставке")],
  ['delivered', t("Вручены")],
];
const archivedOrderColumns = [
  ['cancelled', t("Отменены")],
  ['expired', t("Срок счёта истёк")],
];

function orderShortId(order) {
  return '№ ' + order.id.slice(0, 8).toUpperCase();
}

function compareDelivery(first, second) {
  if (first.deliverySlot !== second.deliverySlot) {
    if (!first.deliverySlot) return 1;
    if (!second.deliverySlot) return -1;
    return first.deliverySlot.localeCompare(second.deliverySlot);
  }
  return first.createdAt.localeCompare(second.createdAt);
}

function OrderBoard({ orders, onSave, publicDemo, onRefresh, initialOrder }) {
  const [date, setDate] = useState('');
  const [archived, setArchived] = useState(false);
  const [mobileStage, setMobileStage] = useState('new');
  const [openId, setOpenId] = useState(initialOrder);
  const [draggedId, setDraggedId] = useState(null);
  const [highlight, setHighlight] = useState(null);
  const [announcement, setAnnouncement] = useState('');
  const { run, busy, error } = useAction();
  const board = useRef(null);
  const cardButtons = useRef(new Map());
  const columns = archived ? archivedOrderColumns : activeOrderColumns;
  const visibleOrders = orders.filter((order) => !date || order.deliverySlot.slice(0, 10) === date).sort(compareDelivery);
  const opened = orders.find((order) => order.id === openId);
  const dragged = orders.find((order) => order.id === draggedId);
  const nextTarget = dragged?.status === 'new' ? 'invoiced' : sellerOrderActions[dragged?.status]?.target;

  function closeOrder() {
    setOpenId(null);
    requestAnimationFrame(() => {
      const button = cardButtons.current.get(openId);
      if (button?.getClientRects().length) button.focus();
      else board.current?.focus();
    });
  }

  function update(saved) {
    const previous = orders.find((order) => order.id === saved.id);
    onSave(saved);
    if (previous?.status === saved.status) return;
    setAnnouncement(orderShortId(saved) + ' · ' + saved.statusLabel);
    if (columns.some(([code]) => code === saved.status)) {
      setMobileStage((stage) => stage === previous?.status ? saved.status : stage);
    }
  }

  function move(order) {
    if (order.status === 'new' || order.status === 'invoiced') {
      setOpenId(order.id);
      return;
    }
    const next = sellerOrderActions[order.status];
    if (!next || busy) return;
    run(async () => {
      try {
        const focusWasInCard = cardButtons.current.get(order.id)?.closest('li')?.contains(document.activeElement);
        update(await saveSellerOrder(order.id, next.action));
        if (focusWasInCard) requestAnimationFrame(() => cardButtons.current.get(order.id)?.focus({ preventScroll: true }));
      } catch (failure) {
        if (failure.status === 409) onRefresh();
        throw failure;
      }
    });
  }

  function endDrag() {
    setDraggedId(null);
    setHighlight(null);
  }

  return <section className="orders-workspace" aria-label={t("Доска заказов")}>
    <div className="board-tools">
      <div className="board-view" role="group" aria-label={t("Раздел заказов")}>
        <button type="button" aria-pressed={!archived} onClick={() => { setArchived(false); setMobileStage('new'); }}>{t("Заказы")}</button>
        <button type="button" aria-pressed={archived} onClick={() => { setArchived(true); setMobileStage('cancelled'); }}>{t("Архив")}</button>
      </div>
      <label className="board-date">{t("Дата доставки")}
        <input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
      </label>
      {date && <button type="button" className="button outline board-reset" onClick={() => setDate('')}>{t("Все даты")}</button>}
      <label className="board-mobile-stage">{t("Статус заказа")}
        <select value={mobileStage} onChange={(event) => setMobileStage(event.target.value)}>
          {columns.map(([code, label]) => <option key={code} value={code}>
            {label} · {visibleOrders.filter((order) => order.status === code).length}
          </option>)}
        </select>
      </label>
    </div>
    <p className="board-announcement" role="status">{announcement}</p>
    <ErrorText error={error} />
    <div className="orders-board" data-archived={archived} ref={board} tabIndex={0} role="region" aria-label={t("Статусы заказов")}>
      {columns.map(([code, label]) => {
        const entries = visibleOrders.filter((order) => order.status === code);
        return <section key={code} className="board-column" data-active-mobile={mobileStage === code}
          data-stage={code} data-drop-target={highlight === code}
          aria-labelledby={'order-stage-' + code}
          onDragOver={(event) => {
            if (busy || !dragged || nextTarget !== code) return;
            event.preventDefault();
            event.dataTransfer.dropEffect = 'move';
            setHighlight(code);
          }}
          onDragLeave={(event) => {
            if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setHighlight((current) => current === code ? null : current);
          }}
          onDrop={(event) => {
            if (!dragged || nextTarget !== code || busy) return;
            event.preventDefault();
            endDrag();
            move(dragged);
          }}>
          <div className="board-column-head">
            <h3 id={'order-stage-' + code}><span aria-hidden="true" />{label}</h3>
            <span className="board-count" aria-label={t("Количество заказов") + ' · ' + entries.length}>{entries.length}</span>
          </div>
          {entries.length ? <ul className="board-cards">{entries.map((order) => {
            const next = sellerOrderActions[order.status];
            const canMove = order.status === 'new' || Boolean(next);
            return <li key={order.id} className="board-card" data-dragging={draggedId === order.id}
              draggable={canMove && !busy} onDragStart={(event) => {
                if (!canMove || busy) { event.preventDefault(); return; }
                event.dataTransfer.effectAllowed = 'move';
                event.dataTransfer.setData('text/plain', order.id);
                setDraggedId(order.id);
              }} onDragEnd={endDrag}>
              <button type="button" className="board-card-details" onClick={() => setOpenId(order.id)}
                ref={(node) => {
                  if (node) cardButtons.current.set(order.id, node);
                  else cardButtons.current.delete(order.id);
                }}>
                <span className="board-card-meta">
                  <span>{orderShortId(order)}</span>
                  {canMove && <span className="board-grip" aria-hidden="true" />}
                </span>
                <span className="board-card-title">{order.title}</span>
                {order.items?.length > 1 && <span className="board-card-extra">
                  {t("Позиций в заказе")} · {order.items.length}
                </span>}
                <span className="board-card-date">{order.deliverySlot ?
                  dateLabel(order.deliverySlot.slice(0, 10)) + ' · ' + order.deliverySlot.slice(11).replace('-', '–') : t("Время по согласованию")}</span>
                <strong>{money(order.total ?? order.price)}</strong>
              </button>
              {canMove && <button type="button" className="board-move" disabled={busy} onClick={() => move(order)}>
                {order.status === 'new' ? t("Отметить счёт") : next.label}<span aria-hidden="true">→</span>
              </button>}
            </li>;
          })}</ul> : <p className="board-empty">{date ? t("Нет заказов на эту дату") : t("Нет заказов")}</p>}
        </section>;
      })}
    </div>
    {opened && <Modal onClose={closeOrder} wide><Panel title={orderShortId(opened)}>
      <ShopOrder key={opened.id} order={opened} publicDemo={publicDemo} onSave={update} />
    </Panel></Modal>}
  </section>;
}

function Seller({ categories, occasions, colors, cities, user, openAuth, publicDemo, onApproval }) {
  const [data, setData] = useState(null);
  const [shopId, setShopId] = useState(null);
  const [tab, setTab] = useState('orders');
  const [edit, setEdit] = useState(null);
  const [message, setMessage] = useState('');
  const { run, busy, error } = useAction();
  function refresh() {
    run(async () => {
      const result = await api('seller/');
      setData((current) => ({ ...result, orders: mergeOrderSnapshot(current?.orders, result.orders) }));
      const orderShop = result.orders.find((order) => order.id === linkedOrder)?.shop.id;
      setShopId((current) => result.shops.some((shop) => shop.id === current) ? current : orderShop ?? result.shops[0].id);
    });
  }
  useEffect(() => {
    setData(null);
    if (user?.seller) refresh();
  }, [user]);
  const shop = data?.shops.find((entry) => entry.id === shopId);
  usePolling(user?.seller && shop && tab === 'orders' ? 'seller/shops/' + shop.id + '/orders/' : null, ({ orders: fresh }) => {
    setData((current) => {
      if (!current) return current;
      const unchanged = current.orders.filter((order) => order.shop.id !== shopId);
      const updated = mergeOrderSnapshot(current.orders, fresh);
      return { ...current, orders: [...unchanged, ...updated] };
    });
  });
  const shopOrders = data?.orders.filter((order) => order.shop.id === shopId) ?? [];
  return <main className="wrap seller-page">
    <p className="eyebrow">{t("Флоривея")}</p><h1>{t("Кабинет магазина")}</h1>
    {!user && <button className="button primary action-spaced" onClick={openAuth}>{t("Войти")}</button>}
    {user && !user.seller && <ShopApplication cities={cities} user={user} onApproval={onApproval} />}
    <ErrorText error={error} />
    {user?.seller && !data && busy && <Loader block label={t("Загрузка кабинета")} />}
    {shop && <>
      <div className="seller-tools">
        <label>{t("Магазин")}<select value={shopId} onChange={(event) => { setShopId(Number(event.target.value)); setEdit(null); setMessage(''); }}>
          {data.shops.map((entry) => <option key={entry.id} value={entry.id}>{entry.name} · {entry.city}</option>)}
        </select></label>
        <button className="button outline" disabled={busy} onClick={refresh}><PendingLabel busy={busy}>{t("Обновить")}</PendingLabel></button>
      </div>
      <div className="filters">
        <button aria-pressed={tab === 'orders'} onClick={() => setTab('orders')}>{t("Заказы")}</button>
        <button aria-pressed={tab === 'products'} onClick={() => setTab('products')}>{t("Товары")}</button>
        <button aria-pressed={tab === 'delivery'} onClick={() => setTab('delivery')}>{t("Доставка")}</button>
        <button aria-pressed={tab === 'social'} onClick={() => setTab('social')}>{t("Соцсети")}</button>
      </div>
      {tab === 'delivery' && <DeliveryEditor key={shop.id} shop={shop} onSave={(saved) =>
        setData((current) => ({ ...current, shops: current.shops.map((entry) => entry.id === saved.id ? saved : entry) }))} />}
      {tab === 'social' && <ShopSocialEditor key={shop.id} shop={shop} onSave={(saved) =>
        setData((current) => ({ ...current, shops: current.shops.map((entry) => entry.id === saved.id ? saved : entry) }))} />}
      {tab === 'orders' && <OrderBoard key={shop.id} orders={shopOrders}
        initialOrder={shopOrders.some((order) => order.id === linkedOrder) ? linkedOrder : null} publicDemo={publicDemo} onRefresh={refresh}
        onSave={(saved) => setData((current) => ({
          ...current,
          orders: current.orders.map((entry) => entry.id === saved.id ? mergeOrderSnapshot([entry], [saved])[0] : entry),
        }))} />}
      {tab === 'products' && <>
        <button className="button primary" onClick={() => { setEdit('new'); setMessage(''); }}>{t("Добавить товар")}</button>
        {message && <p className="status" role="status">{message}</p>}
        <div className="seller-products">{data.products.filter((product) => product.shop.id === shopId).map((product) => <article key={product.id} className="order-row">
          <img src={product.image} alt="" /><div><h3>{product.title}</h3><p>{money(product.price)} · {product.active ? t("Опубликован") : t("Скрыт")}</p>
            {product.stock != null && <p>{product.stock === 0 ? t("Нет в наличии") : t("Доступно к заказу: ") + product.stock}</p>}
            <button className="button outline" disabled={busy} onClick={() => run(async () => {
              const fresh = await api('seller/shops/' + shop.id + '/products/' + product.id + '/');
              setEdit(fresh.product);
              setMessage('');
            })}><PendingLabel busy={busy}>{t("Редактировать")}</PendingLabel></button></div>
        </article>)}</div>
        {edit && (edit === 'new' || edit.shop.id === shop.id) && <Modal onClose={() => setEdit(null)}><Panel title={edit === 'new' ? t("Новый товар") : t("Редактирование")}>
          <ProductEditor key={edit.id ?? 'new'} shop={shop} product={edit === 'new' ? null : edit} categories={categories} occasions={occasions} colors={colors}
            onSave={(saved) => {
              setData((current) => ({ ...current, products: [saved, ...current.products.filter((entry) => entry.id !== saved.id)] }));
              setEdit(null);
              setMessage(t("Товар сохранён."));
            }} />
        </Panel></Modal>}
      </>}
    </>}
  </main>;
}

function VideoHero({ city }) {
  const video = useRef(null);
  useEffect(() => {
    const preference = matchMedia('(prefers-reduced-motion: reduce)');
    const player = video.current;
    function syncPlayback() {
      if (preference.matches) player.pause();
      else player.play().catch(() => {});
    }
    syncPlayback();
    preference.addEventListener('change', syncPlayback);
    return () => preference.removeEventListener('change', syncPlayback);
  }, []);
  return <section className="wrap video-hero" aria-labelledby="hero-title">
    <div className="video-hero-media" aria-hidden="true">
      <video ref={video} muted loop playsInline preload="none"
        poster="/static/assets/floriveya-hero-poster.jpg">
        <source src="/static/assets/floriveya-hero.mp4" type="video/mp4" />
      </video>
    </div>
    <div className="intro video-hero-copy">
      <p className="eyebrow">{t("Цветочный маркетплейс Казахстана")}</p>
      <h1 id="hero-title">{t("Цветы, которые")}<br /><em>{t("говорят.")}</em></h1>
      <p className="intro-copy">{t("Букеты, шоколад и подарки от местных флористов.")}</p>
      <a className="button primary" href={catalogUrl(city?.id)}>{t("Выбрать подарок")} <GiftMark /></a>
    </div>
  </section>;
}

function ProductCard({ item, addToCart }) {
  const external = item.external;
  const externalLink = external ? { target: '_blank', rel: 'noopener noreferrer' } : {};
  return <article className="card">
    <a className="product" href={external?.photos ?? ('/products/' + item.id + '/')} {...externalLink}>
      <div className="photo">
        {external?.illustrationTile ? <div className="florist-catalog-illustration" aria-hidden="true"
          style={{ backgroundPosition: external.illustrationTile }} /> : <img src={item.image} alt="" loading="lazy" />}
        {external && <span className="catalog-image-caption">{t("Иллюстрация")}</span>}
      </div>
      <div className="product-info"><div><h3 lang={item.contentLanguage}>{item.title}</h3><p lang={item.contentLanguage}>{item.description}</p></div><strong>{money(item.price)}</strong></div>
    </a>
    {!external && item.stock !== 0 && item.shop.deliverySlots?.[0] && <p className="card-delivery">
      {item.shop.deliverySlots[0].day === 0 ? t("Сегодня") : item.shop.deliverySlots[0].day === 1 ?
        t("Завтра") : dateLabel(item.shop.deliverySlots[0].date)} · {slotLabel(item.shop.deliverySlots[0])}
    </p>}
    <div className="card-actions">
      <a className="store-link" href={external?.profile ?? ('/shops/' + item.shop.id + '/')}><ShopBadge shop={item.shop} /></a>
      {external ? <a className="external-order-link" href={external.contact} {...externalLink}>{t("Связаться")} <span aria-hidden="true">↗︎</span></a> :
        item.stock === 0 ? <span className="stock-note">{t("Нет в наличии")}</span> :
          <button type="button" className="card-add" aria-label={t("В корзину · ") + item.title} onClick={() => addToCart(item)}>+</button>}
    </div>
  </article>;
}

function ProductMedia({ item }) {
  const [frame, setFrame] = useState(0);
  const drag = useRef(null);
  const images = [item.image, ...(item.photos ?? []).map((photo) => photo.image)];
  const count = images.length;
  const move = (direction) => setFrame((current) => (current + direction + count) % count);
  return <div className="product-gallery">
    <div className={count > 1 ? 'gallery-image swipeable' : 'gallery-image'}
      onPointerDown={(event) => {
        if (count < 2 || !event.isPrimary || event.button !== 0) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        drag.current = { x: event.clientX, y: event.clientY };
      }}
      onPointerUp={(event) => {
        const start = drag.current;
        drag.current = null;
        if (!start) return;
        const dx = event.clientX - start.x;
        if (Math.abs(dx) > 32 && Math.abs(dx) > Math.abs(event.clientY - start.y)) move(dx < 0 ? 1 : -1);
      }}
      onLostPointerCapture={() => { drag.current = null; }}>
      {images.map((source, index) => <img key={index} src={source} hidden={index !== frame}
        draggable={false} alt={count > 1 ? item.title + t(" · фото ") + (index + 1) : item.title} />)}
    </div>
    {count > 1 && <>
      <button type="button" className="gallery-arrow previous" onClick={() => move(-1)} aria-label={t("Предыдущее фото")}>‹</button>
      <button type="button" className="gallery-arrow next" onClick={() => move(1)} aria-label={t("Следующее фото")}>›</button>
      <span className="sr-only" role="status">{t("Фото")} {frame + 1} {t("из")} {count}</span>
    </>}
  </div>;
}

function ProductPage({ item, city, checkout, addToCart }) {
  return <main className="wrap detail-page">
    <a className="back-link" href={catalogUrl(city.city)}>{t("Каталог ·")} {city.cityName}</a>
    <div className="detail-grid">
      <ProductMedia item={item} />
      <section className="detail-summary">
        <a className="store-link" href={'/shops/' + item.shop.id + '/'}><ShopBadge shop={item.shop} /></a>
        <h1 lang={item.contentLanguage}>{item.title}</h1><p lang={item.contentLanguage}>{item.description}</p><strong>{money(item.price)}</strong>
        {item.stock !== 0 && item.shop.deliverySlots?.[0] && <p className="next-delivery">{t("Ближайшее время ·")} {dateLabel(item.shop.deliverySlots[0].date)}, {slotLabel(item.shop.deliverySlots[0])}
        </p>}
        <DeliverySummary price={item.price} fee={item.shop.deliveryFee} terms={item.shop.deliveryTerms} />
        {item.stock === 0 ? <p className="stock-note">{t("Нет в наличии")}</p> : <>
          {item.stock > 0 && item.stock < 10 && <p className="stock-note">{t("Доступно:")} {item.stock}</p>}
          <div className={checkout.user ? 'product-actions signed-in' : 'product-actions'}>
            <button type="button" className="button outline" onClick={() => addToCart(item)}>{t("В корзину")}</button>
            <Checkout item={item} {...checkout} />
          </div>
        </>}
      </section>
    </div>
  </main>;
}

const ratingNumber = new Intl.NumberFormat(formatLocale, { maximumFractionDigits: 1 });

function ShopReviews({ reviews }) {
  if (!reviews?.count) return null;
  return <section id="shop-reviews" className="shop-reviews" aria-labelledby="reviews-title">
    <h2 id="reviews-title">{t("Отзывы о магазине")}</h2>
    <p className="review-average"><strong>{ratingNumber.format(reviews.average)}/5</strong> · {t("Количество оценок")} · {reviews.count}</p>
    <ul className="review-grid">
      {reviews.items.map((item) => <li key={item.id} className="review-card">
        <div className="review-card-heading">
          <strong>{item.rating}/5</strong>
          <time dateTime={item.createdAt}>{dateLabel(item.createdAt.slice(0, 10))}</time>
        </div>
        {item.comment && <p>{item.comment}</p>}
        {item.photo && <a href={item.photo} target="_blank" rel="noopener noreferrer" aria-label={t("Открыть фото отзыва")}>
          <img src={item.photo} alt={t("Фото от покупателя")} loading="lazy" />
        </a>}
      </li>)}
    </ul>
  </section>;
}

function ShopPage({ page, addToCart }) {
  const profiles = socialProfiles.filter(({ id }) => page.shop.socialLinks?.[id]);
  return <main className="wrap detail-page">
    <a className="back-link" href={catalogUrl(page.city)}>{t("Каталог ·")} {page.cityName}</a>
    <div className="shop-heading">
      {page.shop.logo && <img src={page.shop.logo} alt="" />}
      <div><p className="eyebrow">{page.cityName}</p><h1>{page.shop.name}</h1>
        {page.reviews?.count > 0 && <a className="shop-rating" href="#shop-reviews">
          <strong>{ratingNumber.format(page.reviews.average)}/5</strong> · {t("Отзывы")}
        </a>}
      </div>
    </div>
    {profiles.length > 0 && <nav className="shop-social-links" aria-label={t("Соцсети магазина")}>
      {profiles.map(({ id, label }) => <a className="button outline" key={id} href={page.shop.socialLinks[id]}
        target="_blank" rel="noopener noreferrer">{label}<span aria-hidden="true">↗︎</span></a>)}
    </nav>}
    <div className="grid">{page.products.map((item) => <ProductCard key={item.id} item={item} addToCart={addToCart} />)}</div>
    {!page.products.length && <p className="empty">{t("У этого магазина пока нет опубликованных товаров.")}</p>}
    <ShopReviews reviews={page.reviews} />
  </main>;
}

function catalogUrl(id) {
  return id ? '/cities/' + id + '/' : '/catalog/';
}

const collectionLinks = [
  { id: 'bouquets', title: t("Букеты"), image: 'peonies.jpg' },
  { id: 'sweets', title: t("Шоколад и сладости"), image: 'chocolate.jpg' },
];

const astanaFloristsPath = '/astana/florists/';
const directoryLanguage = { ru: 0, kk: 1, en: 2 }[locale] ?? 0;

function instagramProfile(shop) {
  return 'https://www.instagram.com/' + shop.handle + '/';
}

function instagramPhotos(shop) {
  return 'https://www.instagram.com/stories/highlights/' + shop.highlight + '/';
}

function floristContact(shop) {
  return shop.whatsapp ? 'https://wa.me/' + shop.whatsapp : instagramProfile(shop);
}

const catalogFloristOffers = astanaFlorists.map((shop) => ({
  id: 'astana-' + shop.handle,
  contentLanguage: locale,
  title: shop.example[directoryLanguage],
  description: t("Цена из Instagram · наличие у магазина"),
  image: shop.illustration ? '/static/assets/' + shop.illustration : null,
  price: shop.price,
  colors: shop.colors,
  shop: { name: shop.name },
  searchText: [shop.name, shop.handle, ...shop.example, ...shop.description].join(' ').toLocaleLowerCase(),
  external: {
    profile: astanaFloristsPath + '#' + shop.handle,
    photos: instagramPhotos(shop),
    contact: floristContact(shop),
    illustrationTile: shop.illustrationTile,
  },
}));

function AstanaFloristsLink({ city }) {
  return <a className="florists-entry" href={catalogUrl(city.id) + '?category=bouquets'}>
    <span><strong>{t("Букеты в Астане")}</strong><span>{t("Букеты местных цветочных в каталоге")}</span></span>
    <span aria-hidden="true" className="florists-entry-arrow">→</span>
  </a>;
}

function AstanaFlorists() {
  return <main className="wrap florists-directory">
    <a className="back-link" href="/">{t("Главная")}</a>
    <section className="florists-hero" aria-labelledby="florists-title">
      <div>
        <h1 id="florists-title">{t("Цветочные Астаны")}</h1>
        <p>{t("Букеты из Instagram и контакты магазинов")}</p>
        <a className="button primary" href="#astana-shops">{t("Посмотреть магазины")} <span aria-hidden="true">↓</span></a>
      </div>
      <img src="/static/assets/peonies.jpg" alt="" width="512" height="760" />
    </section>
    <section id="astana-shops" aria-label={t("Магазины Астаны")}>
      <p className="florists-note">{t("Цены взяты из актуального в Instagram. Наличие, цену и доставку уточняйте напрямую у магазина.")}</p>
      <div className="florists-grid">
        {astanaFlorists.map((shop) => <article className="florist-card" key={shop.handle} id={shop.handle}>
          <div className="florist-heading">
            <h2>{shop.name}</h2>
            <a href={instagramProfile(shop)} target="_blank" rel="noopener noreferrer">{'@' + shop.handle}</a>
          </div>
          <p>{shop.description[directoryLanguage]}</p>
          <p className="florist-address">{shop.address[directoryLanguage]}{shop.hours && ' · ' + shop.hours}</p>
          <div className="florist-example">
            <span>{shop.example[directoryLanguage]}</span>
            <strong>{money(shop.price)}</strong>
          </div>
          <div className="florist-actions">
            <a className="button primary" href={instagramPhotos(shop)}
              target="_blank" rel="noopener noreferrer">{t("Фото и цены")} <span aria-hidden="true">↗︎</span></a>
            <a className="button outline" href={floristContact(shop)}
              target="_blank" rel="noopener noreferrer">{shop.whatsapp ? 'WhatsApp' : 'Instagram'}</a>
          </div>
        </article>)}
      </div>
    </section>
  </main>;
}

function Landing({ city, occasions, astana }) {
  return <main className="landing">
    <VideoHero city={city} />
    <section className="wrap collections" aria-labelledby="collections-title">
      <div className="collection-heading">
        <h2 id="collections-title">{t("Что подарим?")}</h2>
        <a className="collection-link" href={catalogUrl(city?.id)}>{t("Весь каталог")} <GiftMark /></a>
      </div>
      <div className="collection-grid">
        {collectionLinks.map((entry) => <a className="collection" key={entry.id}
          href={catalogUrl(city?.id) + '?category=' + entry.id}>
          <img src={'/static/assets/' + entry.image} alt="" loading="lazy" />
          <div className="collection-caption"><h3>{entry.title}</h3><GiftMark /></div>
        </a>)}
      </div>
    </section>
    {astana && <div className="wrap florists-entry-wrap"><AstanaFloristsLink city={astana} /></div>}
    <section className="wrap occasion-links" aria-labelledby="occasion-title">
      <h2 id="occasion-title">{t("По случаю")}</h2>
      <div>{occasions.map(({ id, name }) => <a className="button outline" key={id}
        href={catalogUrl(city?.id) + '?occasion=' + id}>{name}</a>)}</div>
    </section>
    <section className="wrap landing-guide" id="steps">
      <div><h2>{t("Как заказать")}</h2><a className="collection-link" href={catalogUrl(city?.id)}>{t("Выбрать подарок")} <GiftMark /></a></div>
      <ol>
        <li><h3>{t("Выберите подарок")}</h3><p>{t("Найдите букет или сладости в своём городе и добавьте в корзину.")}</p></li>
        <li><h3>{t("Оформите заказ")}</h3><p>{t("Магазин получит заказ и выставит счёт по указанному телефону.")}</p></li>
        <li><h3>{t("Следите за статусом")}</h3><p>{t("Подтверждение, сборка и доставка появятся в «Моих заказах».")}</p></li>
      </ol>
    </section>
  </main>;
}

const sortOptions = [
  { value: '', label: t("Сначала новые") },
  { value: 'price_asc', label: t("Сначала дешевле") },
  { value: 'price_desc', label: t("Сначала дороже") },
];

function CatalogSort({ value, onChange }) {
  const [open, setOpen] = useState(false);
  const root = useRef(null);
  const trigger = useRef(null);
  const menu = useRef(null);
  const selected = sortOptions.findIndex((option) => option.value === value);
  function close(restoreFocus) {
    setOpen(false);
    if (restoreFocus) trigger.current.focus();
  }
  useEffect(() => {
    if (!open) return;
    menu.current.children[selected]?.focus();
    function dismiss(event) {
      if (!root.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, [open, selected]);

  return <div className="catalog-sort" ref={root}
    onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) close(false); }}
    onKeyDown={(event) => {
      if (event.key === 'Escape' && open) {
        event.preventDefault();
        close(true);
      }
      if (!open || !['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
      event.preventDefault();
      const buttons = [...menu.current.children];
      const index = buttons.indexOf(document.activeElement);
      const target = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 :
        (index + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
      buttons[target].focus();
    }}>
    <button type="button" className="sort-trigger" ref={trigger} aria-expanded={open} aria-haspopup="menu"
      aria-controls={open ? 'catalog-sort-options' : undefined}
      aria-label={t("Сортировка · ") + sortOptions[selected].label}
      onKeyDown={(event) => {
        if (!open && ['ArrowDown', 'ArrowUp'].includes(event.key)) { event.preventDefault(); setOpen(true); }
      }}
      onClick={() => setOpen(!open)}>{sortOptions[selected].label}<span className="chevron" aria-hidden="true" /></button>
    {open && <div className="sort-menu" id="catalog-sort-options" role="menu" aria-label={t("Сортировка")} ref={menu}>
      {sortOptions.map((option) => <button type="button" key={option.value} role="menuitemradio"
        aria-checked={value === option.value} tabIndex={-1} onClick={() => { onChange(option.value); close(true); }}>
        <span>{option.label}</span>{value === option.value && <span aria-hidden="true">✓</span>}
      </button>)}
    </div>}
  </div>;
}

function Catalog({ city, categories, occasions, colors, bookingStart, bookingEnd, chooseCity, addToCart }) {
  const params = new URLSearchParams(location.search);
  const [search, setSearch] = useState(() => (params.get('q') ?? '').slice(0, 100));
  const [category, setCategory] = useState(() => {
    const category = params.get('category') === 'flowers' ? 'bouquets' : params.get('category');
    return categories.some((item) => item.id === category) ? category : '';
  });
  const [sort, setSort] = useState(() => ['price_asc', 'price_desc'].includes(params.get('sort')) ? params.get('sort') : '');
  const [occasion, setOccasion] = useState(() => occasions.some((item) => item.id === params.get('occasion')) ? params.get('occasion') : '');
  const [color, setColor] = useState(() => colors.some((item) => item.id === params.get('color')) ? params.get('color') : '');
  const [when, setWhen] = useState(() => ['today', 'tomorrow'].includes(params.get('when')) ? params.get('when') : '');
  const [deliveryDateFilter, setDeliveryDateFilter] = useState(() => {
    const date = params.get('delivery_date') ?? '';
    return /^\d{4}-\d{2}-\d{2}$/.test(date) && date >= bookingStart && date <= bookingEnd ? date : '';
  });
  const [available, setAvailable] = useState(() => params.get('available') === '1');
  const [price, setPrice] = useState(() => /^\d{1,10}$/.test(params.get('max_price') ?? '') ? params.get('max_price') : '');
  const [result, setResult] = useState(null);
  const [failure, setFailure] = useState('');
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    setResult(null);
    setFailure('');
    if (!city) return;
    const controller = new AbortController();
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries({ category, q: search.trim(), sort, when: deliveryDateFilter ? '' : when, delivery_date: deliveryDateFilter, occasion, color, available: available ? '1' : '', max_price: price })) {
      if (value) query.set(key, value);
    }
    history.replaceState(history.state, '', location.pathname + (query.size ? '?' + query : ''));
    query.set('city', city.id);
    const timer = setTimeout(() => api('catalog/?' + query, { signal: controller.signal })
      .then(({ products }) => setResult(products))
      .catch((error) => { if (error.name !== 'AbortError') setFailure(error.message); }), search ? 200 : 0);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [city, category, retry, search, sort, available, price, when, occasion, color, deliveryDateFilter]);
  const filtered = Boolean(search || category || sort || price || available || when || occasion || color || deliveryDateFilter);
  const searchText = search.trim().toLocaleLowerCase();
  const externalOffers = city?.name_ru === 'Астана' && (!category || category === 'bouquets')
    && !available && !when && !deliveryDateFilter && !occasion
    ? catalogFloristOffers.filter((item) => (!price || item.price <= Number(price))
      && (!color || item.colors.includes(color)) && (!searchText || item.searchText.includes(searchText)))
    : [];
  const results = result && [...externalOffers, ...result];
  if (externalOffers.length && sort) results?.sort((first, second) =>
    sort === 'price_asc' ? first.price - second.price : second.price - first.price);
  const countLabel = new Intl.PluralRules(formatLocale).select(results?.length ?? 0);
  return <main className="catalog-page">
    <section className="catalog wrap" id="catalog">
      <div className="catalog-heading">
        <div><p className="eyebrow">{city?.name || t("Казахстан")}</p><h1>{t("Цветы и подарки")}</h1></div>
        <button className="button outline" onClick={chooseCity}>{city ? t("Сменить город") : t("Выбрать город")}</button>
      </div>
      <div className="filters catalog-categories" role="group" aria-label={t("Категории")}>
        {[{ id: '', name: t("Все товары") }, ...categories].map((item) => <button type="button" key={item.id}
          aria-pressed={category === item.id} onClick={() => setCategory(item.id)}>{item.name}</button>)}
      </div>
      <div className="catalog-layout">
        {city && <div className="catalog-toolbar">
          <label className="catalog-search"><span className="sr-only">{t("Поиск по каталогу")}</span>
            <span className="search-icon" aria-hidden="true" />
            <input type="search" value={search} maxLength={100} placeholder={t("Букет, шоколад или магазин")} onChange={(event) => setSearch(event.target.value)} />
          </label>
          <CatalogSort value={sort} onChange={setSort} />
        </div>}
        {city && <aside className="catalog-controls" aria-label={t("Фильтры каталога")}>
          <div className="filter-heading"><h2>{t("Фильтры")}</h2>
            {filtered && <button type="button" className="text-button" onClick={() => {
              setSearch(''); setCategory(''); setSort(''); setPrice(''); setAvailable(false); setWhen(''); setOccasion(''); setColor(''); setDeliveryDateFilter('');
            }}>{t("Сбросить")}</button>}
          </div>
          <label>{t("Цена до, ₸")}<input type="text" inputMode="numeric" placeholder={t("Без ограничения")} maxLength={10} value={price}
            onChange={(event) => setPrice(event.target.value.replace(/[^0-9]/g, ''))} /></label>
          <div className="slot-choices catalog-days" role="group" aria-label={t("День доставки")}>
            {[['today', t("Сегодня")], ['tomorrow', t("Завтра")]].map(([value, label]) =>
              <button type="button" key={value} aria-pressed={!deliveryDateFilter && when === value} onClick={() => {
                setDeliveryDateFilter('');
                setWhen(!deliveryDateFilter && when === value ? '' : value);
              }}>{label}</button>)}
          </div>
          <label>{t("Дата доставки")}<input type="date" min={bookingStart} max={bookingEnd} value={deliveryDateFilter}
            onChange={(event) => { setDeliveryDateFilter(event.target.value); setWhen(''); }} /></label>
          <div className="catalog-occasion">
            <p>{t("Цвет")}</p>
            <div className="slot-choices color-options" role="group" aria-label={t("Цвет")}>
              {colors.map(({ id, name }) => <button type="button" key={id} aria-pressed={id === color}
                onClick={() => setColor(id === color ? '' : id)}><ColorDot id={id} />{name}</button>)}
            </div>
          </div>
          <div className="catalog-occasion">
            <p>{t("Повод")}</p>
            <div className="slot-choices" role="group" aria-label={t("Повод")}>
              {occasions.map(({ id, name }) => <button type="button" key={id} aria-pressed={id === occasion}
                onClick={() => setOccasion(id === occasion ? '' : id)}>{name}</button>)}
            </div>
          </div>
          <label className="catalog-check"><input type="checkbox" checked={available} onChange={(event) => setAvailable(event.target.checked)} /> {t("В наличии")}</label>
        </aside>}
        <div className="catalog-results">
          {city && <p className="result-count" role="status">{results && results.length + ' ' +
            ({ one: t("товар"), few: t("товара") }[countLabel] || t("товаров"))}</p>}
          <div className="grid catalog-grid" aria-busy={Boolean(city && !result && !failure)}>
            {!city && <p className="empty">{t("Выберите город, чтобы увидеть предложения местных магазинов.")}</p>}
            {city && failure && <div className="empty"><ErrorText error={failure} />
              <button className="button outline action-spaced" onClick={() => setRetry(retry + 1)}>{t("Повторить")}</button></div>}
            {city && !result && !failure && <div className="empty"><Loader block label={t("Загрузка каталога")} /></div>}
            {results?.length === 0 && <p className="empty">{search || category || price || available || when || occasion || color || deliveryDateFilter ? t("По выбранным условиям ничего не найдено.") : t("В этом городе пока нет опубликованных товаров.")}</p>}
            {results?.map((item) => <ProductCard key={item.id} item={item} addToCart={addToCart} />)}
          </div>
        </div>
      </div>
    </section>
  </main>;
}

function App() {
  const sellerPage = location.pathname === '/seller/';
  const [data, setData] = useState(null);
  const [cityId, setCityId] = useState(() => {
    if (page?.city) return page.city;
    try { return Number(localStorage.getItem('floriveya-city')); }
    catch { return 0; }
  });
  const [view, setView] = useState(null);
  const [notifications, setNotifications] = useState(null);
  const readThrough = useRef('');
  const noticeSession = useRef(0);
  const [created, setCreated] = useState(null);
  const [cart, setCart] = useState(readCart);
  const [cartShop, setCartShop] = useState(null);
  const [cartNotice, setCartNotice] = useState('');
  const returnToCart = useRef(false);
  const { run, busy, error } = useAction();
  function initialize() {
    run(async () => {
      const settings = await api('bootstrap/');
      setData(settings);
      if (!sellerPage && linkedOrder) {
        setView(settings.user ? 'orders' : 'login');
        if (!cityId && settings.detectedCity) setCityId(settings.detectedCity);
        return;
      }
      if (sellerPage || page?.type === 'astana-florists' || !settings.cities.length || settings.cities.some((city) => city.id === cityId)) return;
      if (settings.cities.some((city) => city.id === settings.detectedCity)) setCityId(settings.detectedCity);
      else setView('city');
    });
  }
  useEffect(() => { initialize(); }, []);
  const user = data?.user;
  function receiveNotifications(fresh) {
    setNotifications({ ...fresh, items: fresh.items.map((entry) => ({
      ...entry, unread: entry.unread && entry.at > readThrough.current,
    })) });
  }
  async function refreshNotifications() {
    const session = noticeSession.current;
    const fresh = await api(notificationPath);
    if (session === noticeSession.current) receiveNotifications(fresh);
  }
  useEffect(() => {
    setNotifications(null);
    readThrough.current = '';
    if (!user) return;
    const controller = new AbortController();
    api(notificationPath, { signal: controller.signal }).then((fresh) => {
      if (!controller.signal.aborted) receiveNotifications(fresh);
    }).catch(() => {});
    return () => { controller.abort(); noticeSession.current += 1; };
  }, [user?.phone]);
  usePolling(user ? notificationPath : null, receiveNotifications, 25000);
  const unread = notifications?.items.filter((entry) => entry.unread).length ?? 0;
  const city = data?.cities.find((item) => item.id === cityId);
  function account(mode) { returnToCart.current = false; setView(mode); }
  function setUser(person) { setData((current) => ({ ...current, user: person })); }
  function showOrders() { setCreated(null); setView('orders'); }
  useEffect(() => {
    try { localStorage.setItem(cartKey, JSON.stringify(cart)); }
    catch { /* Keep the cart usable for this page if storage is unavailable. */ }
  }, [cart]);
  useEffect(() => {
    const syncCart = (event) => { if (event.key === cartKey) setCart(readCart()); };
    window.addEventListener('storage', syncCart);
    return () => window.removeEventListener('storage', syncCart);
  }, []);

  function addToCart(item) {
    const row = cart.find((entry) => entry.id === item.id);
    if (item.stock === 0) return;
    const maxQuantity = item.stock ?? 10;
    setCartNotice(row && row.quantity >= maxQuantity ? t("Выбрано доступное количество этого товара.") :
      !row && cart.length >= 20 ? t("В корзине уже 20 разных товаров.") : '');
    setCart((current) => {
      const existing = current.find((entry) => entry.id === item.id);
      if (existing) return current.map((entry) => entry.id === item.id
        ? { ...entry, quantity: Math.max(entry.quantity, Math.min(entry.quantity + 1, maxQuantity)) } : entry);
      if (current.length >= 20) return current;
      return [...current, {
        id: item.id, title: item.title, quantity: 1,
        shop: { id: item.shop.id, name: item.shop.name, city: city?.name ?? page?.cityName, logo: item.shop.logo },
      }];
    });
    setCartShop(item.shop.id);
    setView('cart');
  }
  function setQuantity(id, quantity) {
    setCartNotice('');
    setCart((current) => current.flatMap((row) => row.id !== id ? [row] : quantity ? [{ ...row, quantity }] : []));
  }
  function onOrder(order, lines) {
    if (lines) {
      const purchased = new Map(lines.map((line) => [line.product, line.quantity]));
      setCart((current) => current.flatMap((row) => {
        const quantity = row.quantity - (purchased.get(row.id) ?? 0);
        return quantity > 0 ? [{ ...row, quantity }] : [];
      }));
    }
    setCreated(order);
    setView('orders');
  }
  const checkout = { user, publicDemo: data?.publicDemo, onAuth: () => account('login'), onOrder };
  const cartSize = cart.reduce((total, row) => total + row.quantity, 0);
  return <>
    <header className="top wrap">
      <Brand />
      <LanguageSwitch />
      {user && <NotificationBell unread={unread} onOpen={() => {
        setView('notifications');
        refreshNotifications().catch(() => {});
      }} />}
      {!sellerPage && <nav aria-label={t("Навигация")}><a href={catalogUrl(city?.id ?? page?.city)} aria-current={['catalog', 'city'].includes(page?.type) ? 'page' : undefined}>{t("Каталог")}</a><a href="/#steps">{t("Как заказать")}</a></nav>}
      <div className="top-actions">
        {data && !sellerPage && page && <button className="button outline" onClick={() => { setCartNotice(''); setView('cart'); }}>{t("Корзина")}{cartSize > 0 && ' · ' + cartSize}
        </button>}
        {data && !sellerPage && <button id="city-button" className="button outline" onClick={() => setView('city')}>{city?.name || t("Выбрать город")}</button>}
        {data && (user ? <>
          {sellerPage && user.seller ? <>
            <a className="button outline" href="/">{t("К витрине")}</a>
            <button className="button outline" onClick={() => setView('profile')}>{t("Настройки аккаунта")}</button>
          </> : <>
            <button className="button outline" onClick={showOrders}>{t("Мои заказы")}</button>
            {user.seller ? <a className="button primary" href="/seller/">{t("Мой кабинет")}</a> :
              <button className="button primary" onClick={() => setView('profile')}>{t("Аккаунт")}</button>}
          </>}
        </> : <>
          <button className="button outline" onClick={() => account('login')}>{t("Войти")}</button>
          <button className="button primary" onClick={() => account('signup')}>{t("Регистрация")}</button>
        </>)}
      </div>
    </header>
    {error && <div className="wrap top-error"><ErrorText error={error} />{!data && <button onClick={initialize} className="button outline">{t("Повторить")}</button>}</div>}
    {!data && busy && <Loader block label={t("Загрузка страницы")} />}
    {page?.type === 'astana-florists' ? <AstanaFlorists /> : data && (sellerPage ? <Seller categories={data.categories} occasions={data.occasions ?? []} colors={data.colors ?? []} cities={data.cities} onApproval={setUser} user={user} publicDemo={data.publicDemo} openAuth={() => account('login')} /> :
      page?.type === 'product' ? <ProductPage item={page.product} city={page} checkout={checkout} addToCart={addToCart} /> :
      page?.type === 'shop' ? <ShopPage page={page} addToCart={addToCart} /> :
      page ? <Catalog city={city} categories={data.categories} occasions={data.occasions ?? []} colors={data.colors ?? []} bookingStart={data.bookingStart} bookingEnd={data.bookingEnd} chooseCity={() => setView('city')} addToCart={addToCart} /> : <Landing city={city} occasions={data.occasions ?? []} astana={data.cities.find((item) => item.name_ru === 'Астана')} />)}
    <footer className="wrap"><Brand /><nav className="footer-links" aria-label={t("Документы")}>
      <a href="/terms/">{t("Пользовательское соглашение")}</a><a href="/privacy/">{t("Политика конфиденциальности")}</a>
    </nav></footer>
    {view && data && <Modal onClose={() => setView(null)} wide={view === 'orders' || view === 'cart'}>
      {view === 'city' && <CityPicker cities={data.cities} onSelect={(id) => {
        try { localStorage.setItem('floriveya-city', id); }
        catch { /* The city can still be selected for this visit. */ }
        if (page) location.assign(catalogUrl(id) + (['city', 'catalog'].includes(page.type) ? location.search : ''));
        else { setCityId(id); setView(null); }
      }} />}
      {(view === 'login' || view === 'signup') && <AuthForm key={view} mode={view} onSwitch={setView}
        onUser={(person) => {
          setUser(person);
          setView(returnToCart.current ? 'cart' : linkedOrder && !sellerPage ? 'orders' : null);
          returnToCart.current = false;
        }} />}
      {view === 'cart' && <Cart rows={cart} shopId={cartShop} selectShop={setCartShop} setQuantity={setQuantity}
        notice={cartNotice} checkout={checkout} openLogin={() => { returnToCart.current = true; setView('login'); }} />}
      {view === 'profile' && user && <Profile user={user} onLogout={() => {
        setCreated(null);
        setView(null);
        setUser(null);
      }} />}
      {view === 'orders' && <Orders created={created} focusId={linkedOrder} />}
      {view === 'notifications' && <Notifications data={notifications} refresh={refreshNotifications} onRead={(through) => {
        readThrough.current = through;
        setNotifications((current) => current && { ...current, items: current.items.map((entry) => ({
          ...entry, unread: entry.unread && entry.at > through,
        })) });
      }} />}
    </Modal>}
  </>;
}

createRoot(document.getElementById('root')).render(<App />);

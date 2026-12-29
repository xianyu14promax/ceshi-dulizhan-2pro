(function () {
  'use strict';

  const loginPanel = document.getElementById('panelLogin');
  const registerPanel = document.getElementById('panelRegister');
  const smsPanel = document.getElementById('panelSms');
  const authTitle = document.getElementById('authTitle');
  const tabLogin = document.getElementById('tabLogin');
  const tabRegister = document.getElementById('tabRegister');
  const tabSms = document.getElementById('tabSms');
  if (!loginPanel || !registerPanel) return;

  const MODES = {
    login: { title: PF.t('js_login_title_login', '登录您的账户'), panel: loginPanel, tab: tabLogin, msg: 'loginMsg' },
    register: { title: PF.t('js_login_title_register', '创建新账户'), panel: registerPanel, tab: tabRegister, msg: 'regMsg' },
    sms: { title: PF.t('js_login_title_sms', '手机验证码登录'), panel: smsPanel || loginPanel, tab: tabSms, msg: 'smsMsg' },
  };

  function switchAuth(mode) {
    const active = MODES[mode] ? mode : 'login';
    Object.keys(MODES).forEach(function (key) {
      const m = MODES[key];
      if (!m || !m.tab) return;
      const on = key === active;
      m.tab.classList.toggle('active', on);
      m.tab.setAttribute('aria-selected', on ? 'true' : 'false');
      m.panel.hidden = !on;
      if (m.msg) {
        const el = document.getElementById(m.msg);
        if (el) { el.textContent = ''; el.className = el.id === 'regMsg' ? 'reg-msg' : 'form-msg'; }
      }
    });
    if (authTitle) authTitle.textContent = MODES[active].title;
  }

  document.querySelectorAll('[data-auth-tab]').forEach(function (btn) {
    btn.addEventListener('click', function () { switchAuth(btn.dataset.authTab); });
  });
  document.querySelectorAll('[data-auth-link]').forEach(function (a) {
    a.addEventListener('click', function (e) {
      e.preventDefault();
      switchAuth(a.dataset.authLink);
    });
  });
  if (window.location.hash === '#register') switchAuth('register');
  if (window.location.hash === '#sms') switchAuth('sms');

  const demoFill = document.getElementById('demoFill');
  if (demoFill) {
    demoFill.addEventListener('click', function () {
      document.getElementById('zh').value = 'admin';
      document.getElementById('mm').value = '123456';
      PF.showToast(PF.t('js_demo_filled', '已填入演示账号，点击登录即可'));
    });
  }

  const nextUrl = window.PF_NEXT_URL || '';
  function goNext() {
    window.location.href = nextUrl || '/account';
  }

  // ---------- 获取验证码（60 秒倒计时 + 演示码一键填入） ----------
  function bindCodeFlow(cfg) {
    const btn = document.getElementById(cfg.btnId);
    const input = document.getElementById(cfg.inputId);
    const msg = document.getElementById(cfg.msgId);
    const demoBox = document.getElementById(cfg.demoBoxId);
    const demoVal = document.getElementById(cfg.demoValId);
    const demoFillBtn = document.getElementById(cfg.demoFillId);
    if (!btn || !input) return;

    let timer = null;
    let remain = 0;

    function setMsg(text, kind) {
      if (!msg) return;
      msg.textContent = text || '';
      msg.className = (cfg.msgId === 'regMsg' ? 'reg-msg' : 'form-msg') + (kind ? ' ' + kind : '');
    }

    function startCountdown(seconds) {
      remain = seconds || 60;
      clearInterval(timer);
      btn.disabled = true;
      btn.textContent = PF.t('js_resend_prefix', '重新获取（') + remain + 's' + PF.t('js_resend_suffix', '）');
      timer = setInterval(function () {
        remain -= 1;
        if (remain <= 0) {
          clearInterval(timer);
          btn.disabled = false;
          btn.textContent = cfg.idleText;
        } else {
          btn.textContent = PF.t('js_resend_prefix', '重新获取（') + remain + 's' + PF.t('js_resend_suffix', '）');
        }
      }, 1000);
    }

    btn.addEventListener('click', async function () {
      const target = typeof cfg.target === 'function' ? cfg.target() : '';
      const check = cfg.validate ? cfg.validate(target) : '';
      if (check) { setMsg(check, 'err'); return; }
      btn.disabled = true;
      btn.textContent = PF.t('js_sending', '发送中…');
      try {
        const data = await PF.api(cfg.endpoint, { method: 'POST', body: cfg.body(target) });
        if (data.demo && data.devCode) {
          if (demoBox) demoBox.hidden = false;
          if (demoVal) demoVal.textContent = data.devCode;
          setMsg(cfg.sentText + PF.t('js_dev_code_inline', '（演示模式：验证码 ') + data.devCode + PF.t('js_dev_code_inline_end', '）'), 'ok');
        } else {
          if (demoBox) demoBox.hidden = true;
          if (data.demo && data.codeInConsole) {
            setMsg(PF.t('js_code_console', '演示验证码已打印到服务器命令行窗口（黑窗口），请查看后输入'), 'ok');
          } else {
            setMsg(cfg.sentText, 'ok');
          }
        }
        startCountdown(60);
      } catch (err) {
        const m = /请\s*(\d+)\s*秒|(\d+)\s*seconds?/i.exec(err.message || '');
        setMsg(err.message || PF.t('js_send_failed', '发送失败，请稍后再试'), 'err');
        if (m) {
          startCountdown(parseInt(m[1] || m[2], 10) || 30);
        } else {
          btn.disabled = false;
          btn.textContent = cfg.idleText;
        }
      }
    });

    if (demoFillBtn) {
      demoFillBtn.addEventListener('click', function () {
        if (demoVal && demoVal.textContent) {
          input.value = demoVal.textContent;
          setMsg(PF.t('js_demo_code_filled', '已填入演示验证码'), 'info');
        }
      });
    }

    input.addEventListener('input', function () {
      input.value = input.value.replace(/\D/g, '').slice(0, 6);
    });
  }

  bindCodeFlow({
    btnId: 'regSendCode', inputId: 'regCode', msgId: 'regMsg',
    demoBoxId: 'regDemoCode', demoValId: 'regDemoVal', demoFillId: 'regDemoFill',
    endpoint: '/api/auth/send-code', idleText: PF.t('js_get_code', '获取验证码'),
    target: function () { return document.getElementById('regEmail').value.trim(); },
    validate: function (email) { return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? '' : PF.t('js_email_invalid', '请先输入有效的邮箱地址'); },
    body: function (email) { return { email: email, purpose: 'register' }; },
    sentText: PF.t('js_sent_email', '验证码已发送到邮箱，请查收'),
  });

  bindCodeFlow({
    btnId: 'fgSendCode', inputId: 'fgCode', msgId: 'fgMsg',
    demoBoxId: 'fgDemoCode', demoValId: 'fgDemoVal', demoFillId: 'fgDemoFill',
    endpoint: '/api/auth/send-code', idleText: PF.t('js_get_reset_code', '获取重置验证码'),
    target: function () { return document.getElementById('fgEmail').value.trim(); },
    validate: function (email) { return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? '' : PF.t('js_email_invalid', '请先输入有效的邮箱地址'); },
    body: function (email) { return { email: email, purpose: 'reset' }; },
    sentText: PF.t('js_sent_reset', '重置验证码已发送到邮箱，请查收'),
  });

  bindCodeFlow({
    btnId: 'smsSendCode', inputId: 'smsCode', msgId: 'smsMsg',
    demoBoxId: 'smsDemoCode', demoValId: 'smsDemoVal', demoFillId: 'smsDemoFill',
    endpoint: '/api/auth/send-sms-code', idleText: PF.t('js_get_code', '获取验证码'),
    target: function () { return document.getElementById('smsPhone').value.trim(); },
    validate: function (phone) {
      const digits = String(phone || '').replace(/\D/g, '');
      return digits.length >= 10 && digits.length <= 15 ? '' : PF.t('js_phone_invalid', '请输入有效的手机号（10-15 位数字）');
    },
    body: function (phone) { return { phone: phone, purpose: 'login' }; },
    sentText: PF.t('js_sent_sms', '模拟短信验证码已下发（演示模式）'),
  });

  // ---------- 账号密码登录 ----------
  const loginForm = document.getElementById('loginForm');
  if (loginForm) {
    loginForm.addEventListener('submit', async function (e) {
      e.preventDefault();
      const account = document.getElementById('zh').value.trim();
      const password = document.getElementById('mm').value;
      const msg = document.getElementById('loginMsg');
      const btn = document.getElementById('loginSubmit');
      msg.className = 'form-msg';
      msg.textContent = '';
      if (!account || !password) {
        msg.textContent = PF.t('js_login_required', '请输入账号和密码');
        return;
      }
      btn.disabled = true;
      const original = btn.textContent;
      btn.textContent = PF.t('js_logging_in', '登录中…');
      try {
        await PF.api('/api/auth/login', { method: 'POST', body: { account: account, password: password } });
        PF.track('login', { account: account });
        window.location.href = nextUrl || '/account';
      } catch (err) {
        msg.textContent = err.message || PF.t('js_login_failed_default', '账号或者密码不正确');
        btn.disabled = false;
        btn.textContent = original;
      }
    });
  }

  // ---------- 注册（邮箱验证码必填） ----------
  const registerForm = document.getElementById('registerForm');
  if (registerForm) {
    registerForm.addEventListener('submit', async function (e) {
      e.preventDefault();
      const name = document.getElementById('regName').value.trim();
      const email = document.getElementById('regEmail').value.trim();
      const code = document.getElementById('regCode').value.trim();
      const pwd = document.getElementById('regPwd').value;
      const pwd2 = document.getElementById('regPwd2').value;
      const agree = document.getElementById('regAgree').checked;
      const msg = document.getElementById('regMsg');
      const btn = document.getElementById('registerSubmit');
      msg.className = 'reg-msg';
      msg.textContent = '';
      if (!name) { msg.textContent = PF.t('js_nickname_required', '请填写昵称'); return; }
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { msg.textContent = PF.t('js_email_invalid_simple', '请输入有效的邮箱地址'); return; }
      if (!/^\d{6}$/.test(code)) { msg.textContent = PF.t('js_code6_email', '请输入 6 位邮箱验证码（可点击「获取验证码」）'); return; }
      if (pwd.length < 6) { msg.textContent = PF.t('js_pwd_min6', '密码至少 6 位'); return; }
      if (pwd !== pwd2) { msg.textContent = PF.t('js_pwd_mismatch', '两次输入的密码不一致'); return; }
      if (!agree) { msg.textContent = PF.t('js_agree_required', '请先阅读并同意服务条款与隐私政策'); return; }
      btn.disabled = true;
      const original = btn.textContent;
      btn.textContent = PF.t('js_creating', '创建中…');
      try {
        await PF.api('/api/auth/register', { method: 'POST', body: { name: name, email: email, code: code, password: pwd } });
        PF.track('register', { email: email });
        window.location.href = nextUrl || '/account';
      } catch (err) {
        msg.textContent = err.message || PF.t('js_register_failed', '注册失败');
        msg.className = 'reg-msg err';
        btn.disabled = false;
        btn.textContent = original;
      }
    });
  }

  // ---------- 找回密码（邮箱验证码真重置） ----------
  const forgotBtn = document.getElementById('forgotBtn');
  const forgotPanel = document.getElementById('forgotPanel');
  const fgCancel = document.getElementById('fgCancel');
  if (forgotBtn && forgotPanel) {
    forgotBtn.addEventListener('click', function () {
      const open = forgotPanel.hidden;
      forgotPanel.hidden = !open;
      if (open) {
        const zh = document.getElementById('zh').value.trim();
        const fgEmail = document.getElementById('fgEmail');
        if (zh && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(zh) && !fgEmail.value) fgEmail.value = zh;
        fgEmail.focus();
      }
    });
  }
  if (fgCancel && forgotPanel) {
    fgCancel.addEventListener('click', function () {
      forgotPanel.hidden = true;
      const m = document.getElementById('fgMsg');
      if (m) { m.textContent = ''; m.className = 'form-msg'; }
    });
  }
  const fgSubmit = document.getElementById('fgSubmit');
  if (fgSubmit) {
    fgSubmit.addEventListener('click', async function () {
      const email = document.getElementById('fgEmail').value.trim();
      const code = document.getElementById('fgCode').value.trim();
      const pwd = document.getElementById('fgPwd').value;
      const msg = document.getElementById('fgMsg');
      msg.className = 'form-msg';
      msg.textContent = '';
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { msg.textContent = PF.t('js_reset_email_invalid', '请输入有效的注册邮箱'); msg.className = 'form-msg err'; return; }
      if (!/^\d{6}$/.test(code)) { msg.textContent = PF.t('js_code6', '请输入 6 位邮箱验证码'); msg.className = 'form-msg err'; return; }
      if (pwd.length < 6) { msg.textContent = PF.t('js_new_pwd_min6', '新密码至少 6 位'); msg.className = 'form-msg err'; return; }
      fgSubmit.disabled = true;
      try {
        const data = await PF.api('/api/auth/forgot', { method: 'POST', body: { email: email, code: code, newPassword: pwd } });
        msg.className = 'form-msg ok';
        const okText = PF.t('js_reset_success', '密码已重置，请用新密码登录');
        msg.textContent = data.message || okText;
        PF.showToast(data.message || okText, 2800);
        forgotPanel.hidden = true;
        document.getElementById('zh').value = email;
        document.getElementById('mm').value = '';
        document.getElementById('mm').focus();
        document.getElementById('fgPwd').value = '';
        document.getElementById('fgCode').value = '';
      } catch (err) {
        msg.className = 'form-msg err';
        msg.textContent = err.message || PF.t('js_reset_failed', '重置失败，请检查验证码');
      } finally {
        fgSubmit.disabled = false;
      }
    });
  }

  // ---------- 手机验证码登录（模拟） ----------
  const smsForm = document.getElementById('smsForm');
  if (smsForm) {
    smsForm.addEventListener('submit', async function (e) {
      e.preventDefault();
      const phone = document.getElementById('smsPhone').value.trim();
      const code = document.getElementById('smsCode').value.trim();
      const msg = document.getElementById('smsMsg');
      const btn = document.getElementById('smsSubmit');
      msg.className = 'form-msg';
      msg.textContent = '';
      const digits = phone.replace(/\D/g, '');
      if (digits.length < 10 || digits.length > 15) { msg.textContent = PF.t('js_phone_invalid_simple', '请输入有效的手机号'); return; }
      if (!/^\d{6}$/.test(code)) { msg.textContent = PF.t('js_sms_code6', '请输入 6 位短信验证码'); return; }
      btn.disabled = true;
      const original = btn.textContent;
      btn.textContent = PF.t('js_logging_in', '登录中…');
      try {
        const data = await PF.api('/api/auth/sms-login', { method: 'POST', body: { phone: phone, code: code } });
        PF.track('sms_login', { phone: phone });
        if (data.user) { try { localStorage.setItem('pf_sms_user', data.user.email || ''); } catch (e2) { /* ignore */ } }
        window.location.href = nextUrl || '/account';
      } catch (err) {
        msg.textContent = err.message || PF.t('js_sms_invalid', '验证码不正确');
        msg.className = 'form-msg err';
        btn.disabled = false;
        btn.textContent = original;
      }
    });
  }

  document.querySelectorAll('[data-social]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      PF.showToast(btn.dataset.social + PF.t('js_social_unconfigured', ' 登录未配置 OAuth，请使用账号密码登录（演示账号 admin / 123456）'), 2800);
    });
  });
})();
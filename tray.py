"""Bildirim alanı simgesi: pencere kapalıyken süren indirmeler için.

pywebview'in Windows'ta zaten yüklediği WinForms kullanılır, ek paket gerekmez. Simge pencerenin
arayüz iş parçacığında yaşar; dışarıdan gelen bütün çağrılar oraya aktarılır.
"""

from i18n import tr_text


class Tray:
    def __init__(self, form, icon_path, on_open, on_quit, busy):
        self.form = form            # pywebview'in WinForms penceresi
        self.icon_path = icon_path
        self.on_open = on_open
        self.on_quit = on_quit
        self.busy = busy            # () -> süren/bekleyen iş sayısı
        self.icon = None

    def _ui(self, func):
        from System import Action
        if self.form.InvokeRequired:
            self.form.Invoke(Action(func))
        else:
            func()

    def show(self, text):
        def run():
            if self.icon is None:
                self._create()
            self.icon.Text = text[:63]  # Windows sınırı
        self._ui(run)

    def _create(self):
        import System.Windows.Forms as WinForms
        from System.Drawing import Icon
        menu = WinForms.ContextMenuStrip()
        menu.Items.Add(tr_text("Omreel'i aç")).Click += lambda *_: self.on_open()
        menu.Items.Add(tr_text("Çık")).Click += lambda *_: self._quit()
        icon = WinForms.NotifyIcon()
        icon.Icon = Icon(self.icon_path)
        icon.ContextMenuStrip = menu

        def clicked(_sender, args):
            if args.Button == WinForms.MouseButtons.Left:
                self.on_open()

        icon.MouseClick += clicked
        icon.BalloonTipClicked += lambda *_: self.on_open()
        icon.Visible = True
        self.icon = icon

    def _quit(self):
        import System.Windows.Forms as WinForms
        if self.busy():
            answer = WinForms.MessageBox.Show(
                tr_text("Süren indirmeler iptal olur. Omreel kapatılsın mı?"), "Omreel",
                WinForms.MessageBoxButtons.YesNo, WinForms.MessageBoxIcon.Warning,
                WinForms.MessageBoxDefaultButton.Button2)
            if answer != WinForms.DialogResult.Yes:
                return
        self.on_quit()

    def notify(self, title, text):
        def run():
            if self.icon is not None:
                import System.Windows.Forms as WinForms
                self.icon.ShowBalloonTip(6000, title, (text or " ")[:250], getattr(WinForms.ToolTipIcon, "None"))
        self._ui(run)

    def hide(self):
        def run():
            if self.icon is not None:
                self.icon.Visible = False
                self.icon.Dispose()
                self.icon = None
        self._ui(run)

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))

def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/filename)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

class SessionTests(unittest.TestCase):
    def setUp(self):
        self.session=module('session','session-controls.py')
        self.menu=module('control_center','control-center.py')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)

    def test_nmcli_escaped_ssid_and_bssid(self):
        fields=self.menu.nm_fields(r'AA\:BB\:CC\:DD\:EE\:FF:My\:WiFi:91:WPA2:wlan0')
        self.assertEqual(fields,['AA:BB:CC:DD:EE:FF','My:WiFi','91','WPA2','wlan0'])

    def test_menu_rejects_free_text_and_cancel(self):
        with patch.object(self.menu.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'untrusted\n','')):
            self.assertIsNone(self.menu.choose('Test',[('safe','value')]))
        with patch.object(self.menu.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'0\n','')):
            self.assertEqual(self.menu.choose('Test',[('safe','value')]),'value')

    def test_bluetooth_opens_bluetui_in_a_floating_terminal(self):
        def which(name):
            return f'/usr/bin/{name}' if name in ('kitty', 'bluetui') else None
        with patch.object(self.menu.shutil, 'which', side_effect=which), \
             patch.object(self.menu.subprocess, 'Popen') as popen:
            result = self.menu.bluetooth()
        args = popen.call_args.args[0]
        self.assertEqual(args[0], 'kitty')
        self.assertIn('--class', args)
        self.assertIn('bluetui', args)
        self.assertIn('Victoria · Bluetooth', args)
        self.assertNotIn('--hold', args)
        self.assertEqual(result, 'close')

    def test_control_center_closes_after_launching_bluetooth(self):
        with patch.object(self.menu, 'bluetooth', return_value='close'), \
             patch.object(self.menu, 'choose', side_effect=[lambda: self.menu.bluetooth(), None]) as choose:
            self.menu.main()
        self.assertEqual(choose.call_count, 1)

    def test_bluetooth_falls_back_to_blueman_when_bluetui_is_missing(self):
        with patch.object(self.menu.shutil, 'which', side_effect=lambda name: '/usr/bin/blueman-manager' if name == 'blueman-manager' else None), \
             patch.object(self.menu.subprocess, 'Popen') as popen:
            self.menu.bluetooth()
        popen.assert_called_once_with(['blueman-manager'], start_new_session=True, env=self.menu.ENV)

    def test_idle_off_by_default_and_order_validation(self):
        self.assertNotIn('timeout', self.session.idle_command({}))
        self.assertIn('before-sleep', self.session.idle_command({}))
        args=self.session.idle_command({'idle_enabled':True,'idle_lock_minutes':5,'idle_screen_minutes':10,'idle_suspend_minutes':0})
        self.assertIn('300',args);self.assertIn('600',args)
        self.assertFalse(any(value.endswith(' suspend') for value in args))
        self.assertIn('before-sleep',args)
        with self.assertRaises(ValueError):self.session.idle_command({'idle_enabled':True,'idle_lock_minutes':10,'idle_screen_minutes':5})

    def test_performance_overlay_preserves_user_preferences(self):
        mango=self.home/'mango';local=mango/'local';local.mkdir(parents=True)
        (mango/'config.conf').write_text('source=./local/custom.conf\n')
        original='animations=1\nblur=1\ngap_inner_horizontal=11\n'
        (local/'custom.conf').write_text(original)
        with patch.object(self.session,'MANGO',mango),patch.object(self.session,'LOCAL',local),patch.object(self.session,'check_mango'),patch.object(self.session.shutil,'which',return_value=None):
            self.assertTrue(self.session.performance())
            self.assertIn('blur=0',(local/'performance.conf').read_text())
            self.assertFalse(self.session.performance())
            self.assertNotIn('blur=0',(local/'performance.conf').read_text())
        self.assertEqual((local/'custom.conf').read_text(),original)
        self.assertEqual((mango/'config.conf').read_text().count('source=./local/performance.conf'),1)

    def test_screen_power_is_not_changed_when_lock_fails(self):
        with patch.object(self.session,'lock_screen',side_effect=RuntimeError('Lock failed')),patch.object(self.session,'command') as command:
            with self.assertRaises(RuntimeError):self.session.screens(False)
            command.assert_not_called()

    def test_screen_resume_uses_saved_names_when_outputs_are_hidden(self):
        runtime=self.home/'runtime';runtime.mkdir()
        (runtime/'screens.json').write_text(json.dumps(['DP-1','HDMI-A-1']))
        with patch.object(self.session,'RUNTIME',runtime),patch.object(self.session,'monitor_names',return_value=[]) as query,patch.object(self.session,'set_screens') as power:
            self.session.screen_resume()
            query.assert_not_called()
            power.assert_called_once_with(True,['DP-1','HDMI-A-1'])
            self.assertTrue((runtime/'screen-resumed').exists())

    def test_screen_off_refuses_without_active_resume_watcher(self):
        runtime=self.home/'runtime';runtime.mkdir()
        with patch.object(self.session,'RUNTIME',runtime),patch.object(self.session,'set_screens') as power:
            with self.assertRaises(RuntimeError):self.session.screen_off_ready()
            power.assert_not_called()

    def test_performance_explicit_state_is_idempotent(self):
        mango=self.home/'mango';local=mango/'local';local.mkdir(parents=True)
        (mango/'config.conf').write_text('')
        with patch.object(self.session,'MANGO',mango),patch.object(self.session,'LOCAL',local),patch.object(self.session,'check_mango'),patch.object(self.session.shutil,'which',return_value=None):
            self.session.performance(True);self.session.performance(True)
            self.assertTrue(self.session.performance_enabled())
            self.session.performance(False);self.session.performance(False)
            self.assertFalse(self.session.performance_enabled())

    def test_screen_watcher_recovers_when_idle_process_exits(self):
        runtime=self.home/'runtime';runtime.mkdir()
        from unittest.mock import MagicMock
        child=MagicMock();child.poll.return_value=1
        with patch.object(self.session,'RUNTIME',runtime),patch.object(self.session,'monitor_names',return_value=['DP-1']),patch.object(self.session.subprocess,'Popen',return_value=child),patch.object(self.session,'set_screens') as power:
            self.session.screen_watch()
            power.assert_called_once_with(True,['DP-1'])
            self.assertFalse((runtime/'screens.json').exists())

    def test_power_client_uses_working_login1_verb(self):
        with patch.object(self.session,'systemd_running',return_value=True):
            self.assertEqual(self.session.power_command('suspend'),['systemctl','--no-ask-password','suspend'])
        with patch.object(self.session,'systemd_running',return_value=False):
            self.assertEqual(self.session.power_command('suspend'),['loginctl','--no-ask-password','suspend'])

    def test_logind_capability_reads_busctl_answer(self):
        result=subprocess.CompletedProcess([],0,'s "na"\n','')
        with patch.object(self.session.shutil,'which',return_value='/usr/bin/busctl'),patch.object(self.session,'command',return_value=result):
            self.assertEqual(self.session.logind_capability('CanHibernate'),'na')

    def test_suspend_locks_before_requesting_power(self):
        with patch.object(self.session,'logind_capability',return_value='yes'),patch.object(self.session,'lock_screen') as lock,patch.object(self.session,'request_power') as power:
            self.session.suspend()
            lock.assert_called_once_with();power.assert_called_once_with('suspend')

    def test_hibernate_without_capability_does_not_lock_or_fail_silently(self):
        with patch.object(self.session,'logind_capability',return_value='na'),patch.object(self.session,'lock_screen') as lock,patch.object(self.session,'request_power') as power:
            with self.assertRaisesRegex(RuntimeError,'disk-backed swap'):
                self.session.hibernate()
            lock.assert_not_called();power.assert_not_called()

    def test_power_request_uses_selected_client(self):
        with patch.object(self.session,'power_command',return_value=['systemctl','--no-ask-password','suspend']),patch.object(self.session,'command') as command,patch.object(self.session,'record'):
            self.session.request_power('suspend')
            command.assert_called_once_with(['systemctl','--no-ask-password','suspend'],timeout=30)

    def test_power_menu_uses_managed_actions(self):
        layout=(ROOT/'config/wlogout/layout').read_text()
        for action in ('suspend','hibernate','poweroff','reboot'):
            self.assertIn(f'session-controls.py {action}',layout)
        self.assertNotIn('systemctl',layout)
        self.assertNotIn('loginctl',layout)

    def test_theme_extensions_are_idempotent_and_keep_custom_css(self):
        extras=module('extras','theme_extras.py')
        config=self.home/'.config';vencord=config/'Vencord/settings';vencord.mkdir(parents=True)
        (vencord/'quickCss.css').write_text('/* my custom CSS */\n')
        colors={'background':'#121212','foreground':'#eeeeee',**{f'color{i}':'#aa7788' for i in range(16)}}
        with patch.object(extras,'HOME',self.home),patch.object(extras,'CONFIG',config),patch.object(extras,'STATE',self.home/'backups'):
            extras.apply(colors, reload=False);colors['color5']='#abcdef';extras.apply(colors, reload=False)
        css=(vencord/'quickCss.css').read_text()
        self.assertIn('my custom CSS',css);self.assertIn('#abcdef',css)
        self.assertEqual(css.count('BEGIN VICTORIA PALETTE'),1)
        self.assertEqual((config/'kitty/kitty.conf').read_text().count('include victoria-colors.conf'),1)
        self.assertIn('#abcdef',(config/'gtk-4.0/gtk.css').read_text())
        self.assertTrue((self.home/'backups/.config/Vencord/settings/quickCss.css').exists())

if __name__=='__main__':unittest.main()

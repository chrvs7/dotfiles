function winboot
    set -l num (efibootmgr | sed -n 's/^Boot\([0-9A-Fa-f]\{4\}\)\*\{0,1\} Windows Boot Manager.*/\1/p' | head -n1)
    if test -z "$num"
        echo "Windows Boot Manager not found"
        return 1
    end
    sudo efibootmgr --bootnext $num; and systemctl reboot
end
